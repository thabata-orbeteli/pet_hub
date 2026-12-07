"""Cadastro do pet (E3.5, `docs/arch/telas.md` §17.11.9) — a validação é do servidor.

Sem campo novo no modelo: o formulário só traduz o que o tutor responde (peso, mês e
ano de nascimento, Sim/Não) para o que `criar_pet` pede. Bravo e necessidades
especiais não têm pré-marcação — resposta não dada é resposta faltando, nunca um
"Não" que o tutor não escolheu."""

import datetime
from decimal import Decimal, InvalidOperation

from nucleo.tempo import hoje_parede

from .models import PELAGENS_POR_ESPECIE, Especie, Pelagem, Raca, Sexo

OBRIGATORIO = "Responda este campo."
MESES = [
    (1, "Janeiro"), (2, "Fevereiro"), (3, "Março"), (4, "Abril"), (5, "Maio"), (6, "Junho"),
    (7, "Julho"), (8, "Agosto"), (9, "Setembro"), (10, "Outubro"), (11, "Novembro"), (12, "Dezembro"),
]  # fmt: skip
PESO_MAXIMO_KG = Decimal("999.99")
ANOS_MAXIMOS_DE_IDADE = 40


def _sim_nao(valor):
    return {"SIM": True, "NAO": False}.get(valor)


class FormularioPet:
    """Lê o `POST`, acumula `erros` por campo e, sem erro, entrega `dados` prontos
    para `criar_pet`. `n_faltas` é o "Faltam {n} respostas." do topo."""

    def __init__(self, post):
        self.post = post
        self.erros = {}
        self.dados = {}
        self.raca = None
        self._validar()

    @property
    def n_faltas(self):
        return len(self.erros)

    @property
    def valido(self):
        return not self.erros

    def valor(self, nome):
        return (self.post.get(nome) or "").strip()

    def _erro(self, campo, texto):
        self.erros.setdefault(campo, texto)

    def _validar(self):
        especie = self.valor("especie")
        if especie not in Especie.values:
            self._erro("especie", "Escolha cão ou gato.")
            especie = None
        nome = self.valor("nome")
        if not nome:
            self._erro("nome", "Informe o nome.")
        elif len(nome) > 80:
            self._erro("nome", "Use até 80 letras.")

        sexo = self.valor("sexo")
        if sexo not in ("", *Sexo.values):
            self._erro("sexo", "Escolha uma das opções.")

        self._raca(especie)
        peso = self._peso()
        pelagem = self._pelagem(especie)
        nascimento = self._nascimento()

        bravo = _sim_nao(self.valor("agressivo"))
        if bravo is None:
            self._erro("agressivo", "Responda sim ou não.")
        especiais = _sim_nao(self.valor("necessidades_especiais"))
        if especiais is None:
            self._erro("necessidades_especiais", "Responda sim ou não.")

        self.dados = {
            "nome": nome,
            "especie": especie,
            "raca": self.raca,
            "peso_kg": peso,
            "data_nascimento": nascimento,
            "pelagem": pelagem,
            "sexo": sexo or None,
            "agressivo": bool(bravo),
            "necessidades_especiais": bool(especiais),
            "castrado": _sim_nao(self.valor("castrado")) is True,
            "acostumado_banho": _sim_nao(self.valor("acostumado_banho")) is True,
            "problema_saude": self.valor("problema_saude"),
            "observacoes_permanentes": self.valor("observacoes_permanentes"),
        }

    def _raca(self, especie):
        valor = self.valor("raca")
        if not valor.isascii() or not valor.isdecimal() or len(valor) > 18:
            self._erro("raca", "Escolha a raça.")
            return
        raca = Raca.objects.filter(pk=int(valor), ativa=True).first()
        if raca is None or (especie and raca.especie != especie):
            self._erro("raca", "Escolha a raça.")
            return
        self.raca = raca

    def _peso(self):
        texto = self.valor("peso_kg").replace(",", ".")
        if not texto:
            self._erro("peso_kg", "Informe o peso em kg.")
            return None
        try:
            peso = Decimal(texto).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            self._erro("peso_kg", "Informe o peso em kg.")
            return None
        if not peso.is_finite() or peso <= 0 or peso > PESO_MAXIMO_KG:
            self._erro("peso_kg", "Informe o peso em kg.")
            return None
        return peso

    def _pelagem(self, especie):
        valor = self.valor("pelagem")
        if not valor and self.raca is not None and self.raca.pelagem_sugerida:
            valor = self.raca.pelagem_sugerida  # a sugestão da raça vale quando o tutor não trocou
        if valor not in Pelagem.values or (especie and Pelagem(valor) not in PELAGENS_POR_ESPECIE[Especie(especie)]):
            self._erro("pelagem", "Escolha a pelagem.")
            return None
        return valor

    def _nascimento(self):
        mes, ano = self.valor("nascimento_mes"), self.valor("nascimento_ano")
        hoje = hoje_parede()
        try:
            if not (mes.isascii() and mes.isdecimal() and ano.isascii() and ano.isdecimal()):
                raise ValueError
            data = datetime.date(int(ano), int(mes), 1)  # mês e ano aproximados: grava o dia 1
        except ValueError:
            self._erro("nascimento", "Informe o mês e o ano.")
            return None
        if data > hoje.replace(day=1) or data.year < hoje.year - ANOS_MAXIMOS_DE_IDADE:
            self._erro("nascimento", "Confira o mês e o ano.")
            return None
        return data
