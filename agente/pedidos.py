"""Leitura dos pedidos nos três canais (CSV, Slack JSON e e-mail .eml) para um formato único."""
from __future__ import annotations

import csv
import email
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email import policy
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

BRT = timezone(timedelta(hours=-3))


@dataclass
class Pedido:
    id: str
    canal: str
    texto: str
    data_hora: datetime
    email: str | None = None
    id_slack: str | None = None
    area_informada: str | None = None  # só para auditoria: quem manda é o cadastro


def le_csv(p: Path) -> list[Pedido]:
    with open(p, encoding="utf-8-sig", newline="") as f:
        return [Pedido(r["id_pedido"], "csv", r["texto"], datetime.strptime(r["data_hora"], "%Y-%m-%d %H:%M"),
                       email=r["email"], area_informada=r["area"]) for r in csv.DictReader(f)]


def le_slack(p: Path) -> list[Pedido]:
    msgs = json.loads(p.read_text(encoding="utf-8"))["messages"]
    return [Pedido(m["pedido_id"], "slack", m["text"],
                   datetime.fromtimestamp(float(m["ts"]), BRT).replace(tzinfo=None), id_slack=m["user"]) for m in msgs]


def le_eml(p: Path) -> Pedido:
    m = email.message_from_bytes(p.read_bytes(), policy=policy.default)
    corpo = m.get_body(("plain",)).get_content().strip()
    blocos = [b.strip() for b in re.split(r"\r?\n\s*\r?\n", corpo) if b.strip()]
    # tira a saudação e a assinatura; a área da assinatura não serve para autorização
    miolo = [b for b in blocos if not re.match(r"(?i)(ol[áa], time|obrigad|att|abs)", b)]
    area = blocos[-1].splitlines()[-1].strip() if len(blocos) > 1 else None
    return Pedido(p.stem, "email", " ".join(miolo) or corpo, parsedate_to_datetime(m["Date"]).replace(tzinfo=None),
                  email=parseaddr(m["From"])[1], area_informada=area)


def le_todos(base: Path) -> list[Pedido]:
    d = base / "pedidos"
    return (le_csv(d / "pedidos.csv") + le_slack(d / "slack_export.json")
            + [le_eml(p) for p in sorted((d / "emails").glob("*.eml"))])
