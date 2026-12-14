"""O contato da equipe da plataforma — configuração, nunca fixo no código
(`docs/arch/telas.md` §17.11.19 H, item 33 — T-072).

WhatsApp (link `wa.me`) e e-mail da equipe aparecem no aviso de pausado, no
bloqueado (step 2), na página 500 (§17.11.20) e no e-mail de exclusão
(`docs/arch/seguranca-lgpd.md` §16.4). Os valores são pendência da Thábata
(`docs/status.md` §11.1).

Lê `settings.EQUIPE_WHATSAPP` e `settings.EQUIPE_EMAIL` — variáveis de ambiente de mesmo
nome, lidas no `config/settings.py` (14/12/2026, Thábata). Enquanto não existem —
ou estão vazios —, quem usa mostra só *"fale com a equipe {BRAND.de}"*, sem link:
nunca um número ou e-mail inventado. Sem banco: a página 500 é estática
(§17.11.20 item 2) e também vai ler daqui.
"""

import dataclasses

from django.conf import settings


@dataclasses.dataclass(frozen=True, slots=True)
class ContatoDaEquipe:
    whatsapp: str  # só dígitos, com DDI — o que vai no `wa.me/{whatsapp}`
    email: str

    @property
    def link_whatsapp(self):
        return f"https://wa.me/{self.whatsapp}" if self.whatsapp else ""

    def __bool__(self):
        return bool(self.whatsapp or self.email)


def contato_da_equipe():
    """O contato configurado, lido a cada chamada (respeita `override_settings`). O
    WhatsApp fica só com os dígitos: `+55 (11) 99999-0000` vira `5511999990000`."""
    whatsapp = "".join(
        c for c in str(getattr(settings, "EQUIPE_WHATSAPP", "") or "") if c.isdigit()
    )
    email = str(getattr(settings, "EQUIPE_EMAIL", "") or "").strip()
    return ContatoDaEquipe(whatsapp=whatsapp, email=email)
