"""NeuMF (He và cs., 2017) – sao chép kiến trúc và vòng huấn luyện từ ô 12 của notebook."""
from __future__ import annotations

import logging

import numpy as np
import torch

from . import config as C

log = logging.getLogger(__name__)


class NeuMF(torch.nn.Module):
    def __init__(self, nu: int, ni: int, f: int):
        super().__init__()
        self.ug, self.ig = torch.nn.Embedding(nu, f), torch.nn.Embedding(ni, f)              # GMF
        self.um, self.im = torch.nn.Embedding(nu, 2 * f), torch.nn.Embedding(ni, 2 * f)      # MLP
        self.l1u, self.l1i = torch.nn.Linear(2 * f, 2 * f, bias=False), torch.nn.Linear(2 * f, 2 * f)
        self.mlp = torch.nn.Sequential(torch.nn.ReLU(), torch.nn.Linear(2 * f, f), torch.nn.ReLU())
        self.out = torch.nn.Linear(2 * f, 1)
        for e in (self.ug, self.ig, self.um, self.im):
            torch.nn.init.normal_(e.weight, std=0.01)

    def forward(self, u, i):
        return self.out(torch.cat([self.ug(u) * self.ig(i),
                                   self.mlp(self.l1u(self.um(u)) + self.l1i(self.im(i)))], -1)).squeeze(-1)

    @torch.no_grad()
    def score_all(self, us) -> np.ndarray:
        dev = self.ig.weight.device
        it = torch.arange(self.ig.num_embeddings, device=dev)
        IG, IM = self.ig(it), self.l1i(self.im(it))
        out = []
        for a in range(0, len(us), 256):
            u = torch.as_tensor(np.asarray(us[a:a + 256]), device=dev)
            out.append(self.out(torch.cat([self.ug(u)[:, None] * IG[None],
                                           self.mlp(self.l1u(self.um(u))[:, None] + IM[None])], -1)).squeeze(-1).float())
        return torch.cat(out).cpu().numpy()


def train_ncf(pu: np.ndarray, pi: np.ndarray, nu: int, ni: int, f: int = C.NCF_FACTORS,
              wd: float = C.NCF_WEIGHT_DECAY, epochs: int = C.NCF_EPOCHS, device: str = "cpu") -> NeuMF:
    """Huấn luyện với 4 mẫu âm / 1 dương, BCE, Adam – đúng như `train_ncf` của notebook
    (khi đã biết số epoch tốt nhất thì không cần tập đánh giá)."""
    torch.manual_seed(C.SEED)
    g = np.random.default_rng(C.SEED)
    model = NeuMF(nu, ni, f).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=C.NCF_LR, weight_decay=wd)
    n = len(pu)
    for ep in range(1, epochs + 1):
        model.train()
        u = np.concatenate([pu, np.repeat(pu, C.NCF_NEG)])
        i = np.concatenate([pi, g.integers(0, ni, n * C.NCF_NEG)])
        y = np.concatenate([np.ones(n), np.zeros(n * C.NCF_NEG)]).astype(np.float32)
        perm = g.permutation(len(u))
        tot = 0.0
        for a in range(0, len(u), C.NCF_BATCH):
            j = perm[a:a + C.NCF_BATCH]
            ub, ib, yb = (torch.as_tensor(x[j], device=device) for x in (u, i, y))
            loss = torch.nn.functional.binary_cross_entropy_with_logits(model(ub, ib), yb)
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += loss.item() * len(j)
        log.info("NCF epoch %d/%d loss %.4f", ep, epochs, tot / len(u))
    return model.eval()
