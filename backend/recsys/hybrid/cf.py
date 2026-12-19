"""NCF (NeuMF) của chế độ CF. Mô hình huấn luyện trên Kaggle (data_cf_4114, scripts/publish_cf_kaggle.py); lớp NeuMF
ở đây giữ nguyên kiến trúc của notebook để nạp state_dict (weights_only).

config["cf"]["ncf"]["loss"]: "bce" (NeuMF gốc) hoặc "ssm" (softmax lấy mẫu K khóa âm / batch – NCF nâng cấp).
`fold_in_ncf` ước lượng vector người học KHÔNG có trong mô hình (người đăng ký mới) từ lịch sử của họ, giữ nguyên
vector khóa học đã huấn luyện – chỉ tối ưu vector người theo đúng hàm mất mát của mô hình.
"""
from __future__ import annotations

import threading

import numpy as np
import torch

from . import config as C


# ---------------------------------------------------------------- NeuMF (nguyên văn notebook)
class NeuMF(torch.nn.Module):
    def __init__(s, nu, ni, f):
        super().__init__()
        s.ug, s.ig = torch.nn.Embedding(nu, f), torch.nn.Embedding(ni, f)
        s.um, s.im = torch.nn.Embedding(nu, 2 * f), torch.nn.Embedding(ni, 2 * f)
        s.l1u, s.l1i = torch.nn.Linear(2 * f, 2 * f, bias=False), torch.nn.Linear(2 * f, 2 * f)
        s.mlp = torch.nn.Sequential(torch.nn.ReLU(), torch.nn.Linear(2 * f, f), torch.nn.ReLU())
        s.out = torch.nn.Linear(2 * f, 1)
        for e in (s.ug, s.ig, s.um, s.im):
            torch.nn.init.normal_(e.weight, std=0.01)

    def forward(s, u, i):
        return s.out(torch.cat([s.ug(u) * s.ig(i), s.mlp(s.l1u(s.um(u)) + s.l1i(s.im(i)))], -1)).squeeze(-1)

    @torch.no_grad()
    def score_vectors(s, ug: torch.Tensor, um: torch.Tensor) -> np.ndarray:
        it = torch.arange(s.ig.num_embeddings)
        IG, IM = s.ig(it), s.l1i(s.im(it))
        return s.out(torch.cat([ug[:, None] * IG[None], s.mlp(s.l1u(um)[:, None] + IM[None])], -1)).squeeze(-1).float().numpy()

    @torch.no_grad()
    def score_all(s, us) -> np.ndarray:
        out = []
        for a in range(0, len(us), 256):
            u = torch.as_tensor(np.asarray(us[a:a + 256]))
            out.append(s.score_vectors(s.ug(u), s.um(u)))
        return np.vstack(out) if out else np.zeros((0, s.ig.num_embeddings), np.float32)


# ---------------------------------------------------------------- fold-in cho người học mới
def _seeded(items: list[int]) -> np.random.Generator:
    return np.random.default_rng(C.SEED + 7919 * len(items) + sum(items))


_NCF_FOLD_LOCK = threading.Lock()


def fold_in_ncf(model: NeuMF, items: list[int], loss: str = "bce", k: int = 256) -> np.ndarray:
    """Khóa toàn cục: hàm tạm tắt requires_grad của mô hình DÙNG CHUNG – không cho hai request chạy chồng."""
    with _NCF_FOLD_LOCK:
        return _fold_in_ncf(model, items, loss, k)


def _fold_in_ncf(model: NeuMF, items: list[int], loss: str = "bce", k: int = 256) -> np.ndarray:
    """Giữ nguyên mọi tham số khóa / MLP; tìm (ug, um) của người theo hàm mất mát lúc huấn luyện:
    - "bce": BCE với 4 khóa âm / lượt (NCF như notebook);
    - "ssm": softmax lấy mẫu – mỗi bước k khóa âm ngẫu nhiên (ngoài lịch sử) dùng chung cho mọi lượt (NCF nâng cấp)."""
    g = _seeded(items)
    ni, f = model.ig.weight.shape
    neg_pool = np.setdiff1d(np.arange(ni), items)
    ug = torch.nn.Parameter(torch.as_tensor(g.normal(0, 0.01, (1, f)), dtype=torch.float32))
    um = torch.nn.Parameter(torch.as_tensor(g.normal(0, 0.01, (1, 2 * f)), dtype=torch.float32))
    opt = torch.optim.Adam([ug, um], lr=C.FOLDIN_LR)
    for p in model.parameters():
        p.requires_grad_(False)
    try:
        pos = np.asarray(items)
        score = lambda i: model.out(torch.cat([ug * model.ig(i), model.mlp(model.l1u(um) + model.l1i(model.im(i)))], -1)).squeeze(-1)  # noqa: E731
        for _ in range(C.FOLDIN_STEPS if loss == "ssm" else 0):
            neg = torch.as_tensor(g.choice(neg_pool, min(k, len(neg_pool)), replace=False))
            zp, zn = score(torch.as_tensor(pos)), score(neg)                           # (n,), (k,)
            z = torch.cat([zp[:, None], zn[None].expand(len(pos), -1)], 1)
            l = torch.nn.functional.cross_entropy(z, torch.zeros(len(pos), dtype=torch.long))
            opt.zero_grad(); l.backward(); opt.step()
        for _ in range(C.FOLDIN_STEPS if loss != "ssm" else 0):
            neg = g.choice(neg_pool, len(items) * C.NCF_NEG)
            i = torch.as_tensor(np.concatenate([pos, neg]))
            y = torch.as_tensor(np.r_[np.ones(len(pos)), np.zeros(len(neg))], dtype=torch.float32)
            logit = model.out(torch.cat([ug * model.ig(i), model.mlp(model.l1u(um) + model.l1i(model.im(i)))], -1)).squeeze(-1)
            l = torch.nn.functional.binary_cross_entropy_with_logits(logit, y)
            opt.zero_grad(); l.backward(); opt.step()
    finally:
        for p in model.parameters():
            p.requires_grad_(True)
    return model.score_vectors(ug.detach(), um.detach())[0]
