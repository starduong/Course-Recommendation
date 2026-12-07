"""3 mô hình CF của lai (ô 3, ô 4 notebook): ItemKNN (cosine), BPR-MF, NCF (NeuMF). Markov bậc 1 đã bỏ (07/12/2026).

Thêm cho phục vụ web: `fold_in_*` ước lượng vector người học KHÔNG có trong mô hình (người đăng ký mới) từ lịch sử
của họ, giữ nguyên vector khóa học đã huấn luyện – chỉ tối ưu vector người theo đúng hàm mất mát của mô hình.
"""
from __future__ import annotations

import threading

import numpy as np
import pandas as pd
import scipy.sparse as sp
import torch

from . import config as C


# ---------------------------------------------------------------- ItemKNN, phổ biến
def itemknn_pop(hist: pd.DataFrame, n_users: int, n_items: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """hist: cột u, i. Trả (S cosine đồng xuất hiện, pop = log1p(số lượt), co = số người học chung từng cặp khóa)."""
    pop = np.log1p(np.bincount(hist.i.values, minlength=n_items)).astype(np.float32)
    X = sp.csr_matrix((np.ones(len(hist), np.float32), (hist.u.values, hist.i.values)), shape=(n_users, n_items))
    X.data[:] = 1
    co = (X.T @ X).toarray().astype(np.float32)
    nr = np.sqrt(np.diag(co)).clip(1e-6)
    S = co / nr[:, None] / nr[None, :]
    np.fill_diagonal(S, 0)
    return S.astype(np.float32), pop, co


# ---------------------------------------------------------------- BPR-MF, NeuMF (nguyên văn notebook)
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


class BPR(torch.nn.Module):
    def __init__(s, nu, ni, f):
        super().__init__()
        s.U, s.I = torch.nn.Embedding(nu, f), torch.nn.Embedding(ni, f)
        s.b = torch.nn.Embedding(ni, 1)
        for e in (s.U, s.I):
            torch.nn.init.normal_(e.weight, std=0.01)
        torch.nn.init.zeros_(s.b.weight)

    def forward(s, u, i):
        return (s.U(u) * s.I(i)).sum(-1) + s.b(i).squeeze(-1)

    @torch.no_grad()
    def score_vectors(s, U: torch.Tensor) -> np.ndarray:
        return (U @ s.I.weight.T + s.b.weight.T).float().numpy()

    @torch.no_grad()
    def score_all(s, us) -> np.ndarray:
        return s.score_vectors(s.U(torch.as_tensor(np.asarray(us))))


def train_cf(kind: str, pu: np.ndarray, pi: np.ndarray, nu: int, ni: int, f: int, wd: float, epochs: int,
             eval_fn=None, log=None):
    """Huấn luyện như notebook: NCF = BCE với 4 khóa âm ngẫu nhiên / lượt; BPR = log-sigmoid cặp (dương, âm).
    eval_fn(model) → nDCG@10 val để dừng sớm (kiên nhẫn 3 epoch). Trả (model, best_val, best_epoch)."""
    torch.manual_seed(C.SEED)
    g = np.random.default_rng(C.SEED)
    model = (NeuMF if kind == "ncf" else BPR)(nu, ni, f)
    opt = torch.optim.Adam(model.parameters(), lr=C.NCF_LR, weight_decay=wd)
    n = len(pu)
    best, best_ep, best_state = -1.0, 0, None
    for ep in range(1, epochs + 1):
        model.train()
        if kind == "ncf":
            u = np.concatenate([pu, np.repeat(pu, C.NCF_NEG)])
            i = np.concatenate([pi, g.integers(0, ni, n * C.NCF_NEG)])
            y = np.concatenate([np.ones(n), np.zeros(n * C.NCF_NEG)]).astype(np.float32)
            perm = g.permutation(len(u))
            for a in range(0, len(u), C.NCF_BS):
                j = perm[a:a + C.NCF_BS]
                ub, ib, yb = (torch.as_tensor(x[j]) for x in (u, i, y))
                loss = torch.nn.functional.binary_cross_entropy_with_logits(model(ub, ib), yb)
                opt.zero_grad(); loss.backward(); opt.step()
        else:
            perm = g.permutation(n)
            ng = g.integers(0, ni, n)
            for a in range(0, n, C.NCF_BS):
                j = perm[a:a + C.NCF_BS]
                ub, ib, jb = (torch.as_tensor(x[j]) for x in (pu, pi, ng))
                loss = -torch.nn.functional.logsigmoid(model(ub, ib) - model(ub, jb)).mean()
                opt.zero_grad(); loss.backward(); opt.step()
        if eval_fn is not None:
            model.eval()
            v = eval_fn(model)
            if log:
                log(f"    {kind} f={f} wd={wd} epoch {ep}: val nDCG@10 {v:.4f}")
            if v > best:
                best, best_ep, best_state = v, ep, {k: x.detach().clone() for k, x in model.state_dict().items()}
            elif ep - best_ep >= C.NCF_PATIENCE:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    return model.eval(), best, best_ep


# ---------------------------------------------------------------- fold-in cho người học mới
def _seeded(items: list[int]) -> np.random.Generator:
    return np.random.default_rng(C.SEED + 7919 * len(items) + sum(items))


def fold_in_bpr(model: BPR, items: list[int]) -> np.ndarray:
    """Giữ nguyên vector khóa; tìm vector người u tối ưu log-sigmoid(u·i⁺ + b⁺ − u·i⁻ − b⁻) trên lịch sử."""
    g = _seeded(items)
    ni, f = model.I.weight.shape
    neg_pool = np.setdiff1d(np.arange(ni), items)
    u = torch.nn.Parameter(torch.as_tensor(g.normal(0, 0.01, (1, f)), dtype=torch.float32))
    opt = torch.optim.Adam([u], lr=C.FOLDIN_LR)
    I, b = model.I.weight.detach(), model.b.weight.detach().squeeze(-1)
    pos = torch.as_tensor(np.asarray(items))
    for _ in range(C.FOLDIN_STEPS):
        neg = torch.as_tensor(g.choice(neg_pool, len(items)))
        s = (u * I[pos]).sum(-1) + b[pos] - (u * I[neg]).sum(-1) - b[neg]
        loss = -torch.nn.functional.logsigmoid(s).mean() + 1e-4 * (u ** 2).sum()
        opt.zero_grad(); loss.backward(); opt.step()
    return model.score_vectors(u.detach())[0]


_NCF_FOLD_LOCK = threading.Lock()


def fold_in_ncf(model: NeuMF, items: list[int]) -> np.ndarray:
    """Khóa toàn cục: hàm tạm tắt requires_grad của mô hình DÙNG CHUNG – không cho hai request chạy chồng."""
    with _NCF_FOLD_LOCK:
        return _fold_in_ncf(model, items)


def _fold_in_ncf(model: NeuMF, items: list[int]) -> np.ndarray:
    """Giữ nguyên mọi tham số khóa / MLP; tìm (ug, um) của người theo BCE với 4 khóa âm / lượt như lúc huấn luyện."""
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
        for _ in range(C.FOLDIN_STEPS):
            neg = g.choice(neg_pool, len(items) * C.NCF_NEG)
            i = torch.as_tensor(np.concatenate([pos, neg]))
            y = torch.as_tensor(np.r_[np.ones(len(pos)), np.zeros(len(neg))], dtype=torch.float32)
            logit = model.out(torch.cat([ug * model.ig(i), model.mlp(model.l1u(um) + model.l1i(model.im(i)))], -1)).squeeze(-1)
            loss = torch.nn.functional.binary_cross_entropy_with_logits(logit, y)
            opt.zero_grad(); loss.backward(); opt.step()
    finally:
        for p in model.parameters():
            p.requires_grad_(True)
    return model.score_vectors(ug.detach(), um.detach())[0]
