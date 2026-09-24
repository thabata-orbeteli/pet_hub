"""BuscaSemResultado — §4.13, §8.20 (E3.3b).

"Quando o relatório fica para depois, o dado ainda nasce agora" (§4.13): cada
busca que devolveu lista vazia vira uma linha, e é isso que no step 2 alimenta
*"12 pessoas procuraram a Vila Assunção e você não tem vaga lá"* (§8.20).

⚠️ **Conta buscas, não pessoas** — minimização (§16). Nada aqui identifica quem
buscou: nem cliente, nem pet, nem CEP, nem endereço. A mesma pessoa buscando
cinco vezes são cinco linhas, e isso é o preço aceito de não guardar quem.
"""

from django.db import models
from django.db.models import Q

from nucleo.models import ModeloImutavel
from pets.models import Especie, Pelagem, Porte


class BuscaSemResultado(ModeloImutavel):
    """Log append-only: o `criada_em` é o `criado_em` herdado do
    `ModeloImutavel`, como na `Reserva` (§3.6.2) e no `AgendamentoEvento`
    (§3.7.5). Espécie, porte e pelagem são o recorte do pet que foi
    procurado — nulos quando a busca não tinha pet."""

    # PROTECT: região é dado curado (§3.8.2) — não some com busca apontando.
    regiao = models.ForeignKey("regioes.Regiao", on_delete=models.PROTECT, related_name="buscas_sem_resultado")
    especie = models.CharField(max_length=4, choices=Especie.choices, null=True, blank=True)
    porte = models.CharField(max_length=7, choices=Porte.choices, null=True, blank=True)
    pelagem = models.CharField(max_length=12, choices=Pelagem.choices, null=True, blank=True)
    # Ids de `Servico`, ordenados; lista vazia quando a busca não tinha carrinho.
    servicos = models.JSONField(default=list, blank=True)

    class Meta:
        verbose_name = "busca sem resultado"
        verbose_name_plural = "buscas sem resultado"
        constraints = [
            # §4.19 — o pet entra inteiro ou não entra: meio pet não é recorte
            # que um relatório consiga agrupar.
            models.CheckConstraint(
                condition=Q(especie__isnull=True, porte__isnull=True, pelagem__isnull=True)
                | Q(especie__isnull=False, porte__isnull=False, pelagem__isnull=False),
                name="busca_sem_resultado_pet_inteiro_ou_nenhum",
            ),
        ]

    def __str__(self):
        return f"{self.regiao} · {self.criado_em:%d/%m %H:%M}"
