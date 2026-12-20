"""Reserva, Agendamento, ItemAgendamento — §3.6.

E2.1: só o esqueleto e as travas do banco; E2.3 trouxe `parada_movel`; E2.5, a
`confirmacao`. A E3.2b trouxe o **snapshot do atendimento** — `valor_centavos`,
`porte`, `pelagem`, `peso_kg`, `condicoes_aplicadas`, `buffer_minutos` — e o
`ItemAgendamento`; a E3.5, o **endereço do atendimento** na `Reserva`
(§3.6.10), e a T-011, o **taxi dog** dela (§3.5.4). `ordem_fila` e o dinheiro entram nas sessões seguintes: cada coluna
chega junto com a funcionalidade que a preenche.
"""

import datetime

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeBoundary, RangeOperators
from django.db import models
from django.db.models import Deferrable, F, Q, Value
from django.db.models.lookups import Exact, IsNull

from catalogo.models import PrecoServico
from nucleo.expressoes import NumNonNulls, TsTzRange
from nucleo.managers import QuerySetComDono, QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase, ModeloImutavel
from nucleo.parametros import parametro
from nucleo.tempo import agora
from pets.models import Pelagem, Porte
from regioes.model_fields import CampoCep


class VoltaDosPets(models.TextChoices):
    """P5 (`multiplos-pets.md` §3.2.2, G58) — o que o tutor prefere na volta do
    taxi dog quando um pet fica pronto muito antes do outro. Só é perguntado em
    reserva com 2+ pets e taxi dog, e só decide alguma coisa se voltar juntos
    estourar o teto de tempo fora de casa do pet shop (`modelagem-dados.md` §3.5.4.2)."""

    JUNTOS = "JUNTOS", "Esperar e trazer juntos"
    SEPARADO = "SEPARADO", "Trazer cada um quando ficar pronto"


class Reserva(ModeloBase):
    """§3.6.2 — o dinheiro e a ida: uma reserva é uma ida a um pet shop só
    (§3.6.4), e agrupa N `Agendamento`, um por pet. O `criada_em` do §3.6.2 é
    o `criado_em` herdado do `ModeloBase`.
    """

    # PROTECT nos dois: a reserva é registro financeiro e permanece (§16.4) —
    # o PerfilCliente é anonimizado, nunca apagado, e o fornecedor é
    # desativado, nunca apagado.
    fornecedor = models.ForeignKey("fornecedores.Fornecedor", on_delete=models.PROTECT, related_name="reservas")
    cliente = models.ForeignKey("contas.PerfilCliente", on_delete=models.PROTECT, related_name="reservas")

    # ─── O endereço do atendimento (§3.6.10, §4.7) — E3.5 ───
    # Aonde a van vai. Snapshot copiado do `contas.Endereco` por `criar_reserva`:
    # se o tutor editar ou apagar a casa depois, a ida de três meses atrás
    # continua verdadeira (§3.6.1). NULO quando ninguém vai até o cliente (fixo
    # sem taxi dog) — "obrigatório no móvel" cruza com `fornecedor.tipo`, então
    # mora no serviço (§4.19); aqui fica só o "inteiro ou nenhum".
    #
    # ⚠️ SEM FK para `Endereco` — exceção deliberada à regra do §3.6.2 ("guarda-se
    # o resultado e mantém-se a FK"). O "de quem é" já está em `cliente`; uma FK
    # para a linha viva seria um segundo caminho até o dado mais sensível do
    # sistema (§16.3), e a anonimização da E7 (§16.4) teria de segui-lo.
    endereco_cep = CampoCep(null=True, blank=True)
    endereco_logradouro = models.CharField(max_length=200, null=True, blank=True)
    endereco_numero = models.CharField(max_length=20, null=True, blank=True)
    endereco_complemento = models.CharField(max_length=100, null=True, blank=True)
    endereco_bairro_texto = models.CharField(max_length=100, null=True, blank=True)
    # PROTECT: região é dado curado (§3.8.2) — não some com reserva apontando.
    # Pode ser um BAIRRO filho da cidade da vaga: é a região do endereço, não a da parada.
    endereco_regiao = models.ForeignKey(
        "regioes.Regiao",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reservas",
    )
    # A marca "bairro escolhido pelo tutor" do `Endereco`, copiada junto (§3.8.1,
    # §3.8.4 — T-062): a montagem do taxi dog (T-030) continua verdadeira se o tutor
    # editar o endereço depois. Fora do CHECK "inteiro ou nenhum" de propósito: não é
    # dado pessoal sozinha e "zerar" é voltar a `False` — sem endereço, `criar_reserva`
    # grava `False`, e a anonimização (§16.4, T-042) a zera junto com os seis.
    endereco_bairro_escolhido_pelo_tutor = models.BooleanField(default=False)

    # ─── O taxi dog (§3.5.4, §3.6.2) — T-011 ───
    # Por RESERVA, não por pet: um taxi dog busca todos os pets da ida. O valor é
    # snapshot do preço declarado no `Fornecedor` na hora da reserva (§4.7); 0 é
    # incluso, e a tela escreve "Incluso", nunca "R$ 0,00" (§4.18). Com taxi dog o
    # endereço acima é obrigatório NA CRIAÇÃO e cai na área do taxi dog — regra de serviço
    # (§4.19): "na área" cruza com `AtendimentoRegiao`, e "taxi dog ⇒ endereço" não
    # vira CHECK porque a anonimização (§16.4) zera o endereço e a reserva continua
    # com o taxi dog que foi comprado.
    taxi_dog = models.BooleanField(default=False)
    taxi_dog_valor_centavos = models.PositiveIntegerField(null=True, blank=True)
    # P5 (G58, T-030) — a volta é da RESERVA, não do pet. "Juntos" é o padrão
    # (`multiplos-pets.md` §3.2.2), e é o que vale também na reserva de um pet só ou
    # sem taxi dog, onde a pergunta não aparece e a coluna não decide nada — por isso
    # sem CHECK cruzando com `taxi_dog`: a regra "só com 2+ pets" conta agendamentos.
    # `db_default`: o INSERT à mão dos testes de banco não precisa conhecê-la.
    volta_dos_pets = models.CharField(
        "volta dos pets (P5)",
        max_length=8,
        choices=VoltaDosPets.choices,
        default=VoltaDosPets.JUNTOS,
        db_default=VoltaDosPets.JUNTOS,
    )

    # ─── O taxi dog encerrado antes do atendimento (G132 (b), T-096) ───
    # O *"Remarcar sem taxi dog"* da busca não realizada (`cancelamentos.md` §4.4): os
    # pets vão para o horário novo e o tutor os leva à loja; o taxi dog de hoje fica com
    # o pet shop. A reserva continua dizendo que o taxi dog foi COMPRADO (`taxi_dog` e o
    # valor, que é dinheiro pago, §4.17) — esta marca diz que ele não vale mais: a
    # montagem não oferece o pet, a remarcação não soma o deslocamento e o cancelamento
    # depois não devolve o taxi dog (ele fica inteiro com o pet shop). Decisão da
    # Thábata, 20/12/2026: uma coluna, e não ler da busca em cada tela.
    taxi_dog_encerrado_em = models.DateTimeField("taxi dog encerrado em", null=True, blank=True)

    # ─── O prazo do Pix, congelado na criação (T-067, A37) ───
    # "A âncora é o que foi combinado" (§4.17, §4.7): o tutor leu "Pague até as
    # 14h20" e é isso que vale, mesmo que `PIX_PRAZO_MINUTOS` mude num deploy
    # depois (decisão da Thábata, 11/12/2026). Quem grava é o `save()` da reserva
    # nova; a tela, as ações do dono e a varredura leem daqui (`prazo_do_pix`).
    pix_expira_em = models.DateTimeField("Pix vale até", editable=False)

    # ─── O Pix confirmado, congelado no "Recebi o Pix" (T-073, Dúvida 1 do PR #183) ───
    # `cancelamento.valor_do_pix` no instante da confirmação: o teto da soma das
    # devoluções (`DevolucaoPix`, trigger da migration 0027). Nulo enquanto o Pix não
    # foi confirmado — e na reserva que nasceu levando o Pix de outra (o Pix é o da
    # original, a raiz da cadeia). Foto: o valor vivo da reserva muda quando um pet
    # sai, o Pix que entrou não (§4.17).
    pix_confirmado_centavos = models.PositiveIntegerField("Pix confirmado (centavos)", null=True, blank=True)

    # ─── A reserva que nasce de outra (G63, §3.6.2) — T-032 ───
    # Referência opcional à reserva de origem. **Genérica, não do taxi dog**: o
    # primeiro produtor é o *"Remarcar com taxi dog"* da busca não realizada
    # (`cancelamentos.md` §4.4 — a original encerra e o tutor faz uma compra nova),
    # mas serve a qualquer reserva que nasce de outra. É o rastro da contestação e
    # o que deixa contar quantas buscas falhadas viraram reserva nova. PROTECT:
    # reserva não se apaga (§16.4), e a nova não pode perder a origem em silêncio.
    originada_de = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reservas_originadas",
        verbose_name="originada de",
    )

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "reserva"
        verbose_name_plural = "reservas"
        constraints = [
            models.CheckConstraint(
                condition=Q(pix_expira_em__gt=F("criado_em")),
                name="reserva_pix_expira_depois_da_criacao",
            ),
            # §4.19 — o endereço entra inteiro ou não entra: a van não sai com
            # meio endereço. Mesmo idioma de `busca_sem_resultado_pet_inteiro_ou_nenhum`,
            # mais uma volta: "inteiro" é também CEP, logradouro e número não
            # vazios. Complemento e bairro podem ser '' — são `blank=True` no
            # `Endereco`, e o ViaCEP devolve bairro vazio em cidade sem
            # codificação por logradouro (§3.8.4). A anonimização (§16.4) zera os
            # seis juntos e cai no ramo "nenhum".
            models.CheckConstraint(
                condition=Q(
                    endereco_cep__isnull=True,
                    endereco_logradouro__isnull=True,
                    endereco_numero__isnull=True,
                    endereco_complemento__isnull=True,
                    endereco_bairro_texto__isnull=True,
                    endereco_regiao__isnull=True,
                )
                | (
                    Q(
                        endereco_cep__isnull=False,
                        endereco_logradouro__isnull=False,
                        endereco_numero__isnull=False,
                        endereco_complemento__isnull=False,
                        endereco_bairro_texto__isnull=False,
                        endereco_regiao__isnull=False,
                    )
                    & ~Q(endereco_cep="")
                    & ~Q(endereco_logradouro="")
                    & ~Q(endereco_numero="")
                ),
                name="reserva_endereco_inteiro_ou_nenhum",
                violation_error_message="O endereço da reserva entra inteiro ou não entra.",
            ),
            # §4.19 — o valor anda com o taxi dog: preenchido (0 = incluso) se e só
            # se há taxi dog. Sem taxi dog, um valor esquecido seria cobrança que
            # ninguém pediu; com taxi dog, valor nulo é o snapshot que faltou (§4.23).
            models.CheckConstraint(
                condition=Q(taxi_dog=True, taxi_dog_valor_centavos__isnull=False)
                | Q(taxi_dog=False, taxi_dog_valor_centavos__isnull=True),
                name="reserva_taxi_dog_com_valor",
                violation_error_message="O valor do taxi dog existe se e só se a reserva tem taxi dog.",
            ),
            # G132 (b) — só se encerra o taxi dog que foi comprado.
            models.CheckConstraint(
                condition=Q(taxi_dog_encerrado_em__isnull=True) | Q(taxi_dog=True),
                name="reserva_taxi_dog_encerrado_so_com_taxi_dog",
                violation_error_message="Só se encerra o taxi dog de uma reserva com taxi dog.",
            ),
        ]

    @property
    def taxi_dog_vale(self):
        """O taxi dog ainda vai buscar e levar os pets — comprado e não encerrado
        (`taxi_dog_encerrado_em`). Quem decide logística lê isto; quem lê o dinheiro
        pago lê `taxi_dog` e o valor."""
        return self.taxi_dog and self.taxi_dog_encerrado_em is None

    def save(self, *args, **kwargs):
        if self.pix_expira_em is None:
            self.pix_expira_em = agora() + datetime.timedelta(minutes=parametro("PIX_PRAZO_MINUTOS"))
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Reserva {self.uuid} · {self.fornecedor}"


class StatusAgendamento(models.TextChoices):
    """§3.7.2 — a máquina de estados. `NAO_COMPARECEU` não é `CANCELADO`:
    consequência financeira própria. Nível de módulo, como `Especie` e `Porte`
    em `pets.models`, porque o `Meta` do `Agendamento` (classe aninhada) não
    enxerga nome do corpo da classe — e porque financeiro e notificações vão
    ler daqui."""

    AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO", "Aguardando pagamento"
    AGENDADO = "AGENDADO", "Agendado"
    EM_ANDAMENTO = "EM_ANDAMENTO", "Em andamento"
    CONCLUIDO = "CONCLUIDO", "Concluído"
    CANCELADO = "CANCELADO", "Cancelado"
    EXPIRADO = "EXPIRADO", "Expirado"
    NAO_COMPARECEU = "NAO_COMPARECEU", "Não compareceu"


class Confirmacao(models.TextChoices):
    """§3.7.1 — status e confirmação são campos DIFERENTES: o primeiro diz onde
    o atendimento está, o segundo se o cliente respondeu à régua (M2/M4).

    **A confirmação é termômetro, não portão** — o caso que quebra é comum: o
    cliente não responde e aparece normalmente. Por isso ela não participa de
    nenhuma transição do §3.7.2.

    `NAO_RESPONDEU` é MATERIALIZADO, não derivado. Quem escreve aqui é o motor
    de notificações (E6, §15); a E2.5 só dá o default (§10.10, decisão 5).
    **No MVP ninguém escreve** (11/12/2026, Thábata — G121 (f)): o WhatsApp é
    simulado e o tutor não tem como responder, e gravar na M4 poria "Sem
    resposta" em toda reserva. O selo fica "Não confirmado" até existir a
    resposta do tutor (envio real, step 2 — G2).
    """

    AGUARDANDO = "AGUARDANDO", "Aguardando"
    CONFIRMADO = "CONFIRMADO", "Confirmado"
    NAO_RESPONDEU = "NAO_RESPONDEU", "Não respondeu"


# §10.2 — os três status que OCUPAM o recurso. `AGUARDANDO_PAGAMENTO` entra: é
# o que trava o slot durante os 20 min da janela de pagamento (§10.8 D1). Fonte
# única da condição das duas exclusion constraints e, adiante, do cálculo de
# disponibilidade.
STATUS_ATIVOS = [
    StatusAgendamento.AGUARDANDO_PAGAMENTO,
    StatusAgendamento.AGENDADO,
    StatusAgendamento.EM_ANDAMENTO,
]


class QuerySetDoAgendamento(QuerySetComDono):
    """`Agendamento` só tem `reserva_id` — empresa e fornecedor chegam por
    join, sem `fornecedor_id` denormalizado (mesmo desenho de `PrecoServico`,
    §3.4.8)."""

    campo_empresa = "reserva__fornecedor__empresa_id"
    campo_fornecedor = "reserva__fornecedor_id"


class Agendamento(ModeloBase):
    """§3.6.2 — um por pet. `profissional` e `van` são o mesmo papel em tipos
    diferentes de fornecedor (§3.5.5.4): exatamente um dos dois, garantido
    pelo CHECK `agendamento_um_recurso`.

    `inicio`/`fim` é o COMBINADO — congelado, só muda por ato explícito
    (agendamento e remarcação). A fila escreve `inicio_previsto`/`fim_previsto`
    (§3.6.9); o atraso mede contra `inicio`, e as exclusion constraints valem
    sobre o combinado.
    """

    # PROTECT em todas: histórico financeiro (§16.4) e eixo do relatório de
    # custo por van (§3.9.3) — nada aqui é apagado em produção.
    reserva = models.ForeignKey(Reserva, on_delete=models.PROTECT, related_name="agendamentos")
    pet = models.ForeignKey("pets.Pet", on_delete=models.PROTECT, related_name="agendamentos")
    # NULO em fornecedor MOVEL.
    profissional = models.ForeignKey(
        "fornecedores.Profissional",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="agendamentos",
    )
    # NULO em fornecedor FIXO.
    van = models.ForeignKey(
        "fornecedores.Van",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="agendamentos",
    )
    # NULO em fornecedor FIXO — anda junto com `van` (CHECK agendamento_van_com_parada,
    # §10.2). PROTECT: a parada é a origem do horário reservado; some só com o agendamento.
    parada_movel = models.ForeignKey(
        "agendamentos.ParadaMovel",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="agendamentos",
    )
    inicio = models.DateTimeField()
    fim = models.DateTimeField()
    inicio_previsto = models.DateTimeField(null=True, blank=True)
    fim_previsto = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=StatusAgendamento.choices,
        default=StatusAgendamento.AGUARDANDO_PAGAMENTO,
    )
    # §3.7.1 — nasce AGUARDANDO; quem escreve depois é a E6 (§10.10, decisão 5).
    confirmacao = models.CharField(
        max_length=13,
        choices=Confirmacao.choices,
        default=Confirmacao.AGUARDANDO,
    )

    # ─── O snapshot do atendimento (§3.6.2, §4.7) — E3.2b ───
    # Os seis saem da `Composicao` (§3.4.9), NUNCA de uma releitura do `Pet` na
    # hora de gravar: entre compor e inserir o tutor pode ter editado o peso, e
    # o que vale é o que decidiu o preço (§3.6.1 — o catálogo é presente, o
    # agendamento é passado).
    #
    # NENHUM tem default, de propósito: snapshot que nasce vazio por
    # esquecimento é falha silenciosa (§4.23). Sem default, quem esquecer leva
    # IntegrityError na cara.
    valor_centavos = models.PositiveIntegerField()
    # Congelados mesmo com a FK para o `Pet` viva ao lado (§4.7): a FK responde
    # "de quem é", o snapshot responde "por que custou isso".
    porte = models.CharField(max_length=7, choices=Porte.choices)
    pelagem = models.CharField(max_length=12, choices=Pelagem.choices)
    peso_kg = models.DecimalField(max_digits=5, decimal_places=2)
    # [{"slug": ..., "acrescimo_minutos": ...}] — §3.3.1. Lista, e não FK para
    # `CondicaoPet`: o acréscimo em minutos é do fornecedor NAQUELE dia, e
    # `IDOSO` é derivado da data do atendimento (R4). Nada disso sobrevive numa
    # FK ao dado vivo.
    condicoes_aplicadas = models.JSONField()
    buffer_minutos = models.PositiveIntegerField()
    # ─── A observação do atendimento (catalogo-servicos.md §6.2) — E3.x4 ───
    # A instrução do tutor para ESTA vez — "tosa bem baixinha, deixar a orelha
    # comprida" —, uma por pet. É o campo que carrega o estilo da tosa (§6.1).
    # Texto livre, na linguagem dele (§6.2.1); `criar_reserva` grava com `strip()`
    # e é a única porta de escrita (readonly no Admin).
    #
    # ⚠️ É o ÚNICO campo daqui COM default: vazio é resposta legítima (a maioria
    # dos banhos não tem instrução), ao contrário do snapshot acima, onde vazio
    # é esquecimento (§4.23). Por isso a migration é um `AddField` sem backfill.
    observacao_atendimento = models.TextField(blank=True, default="")

    # ─── A fila do dia (T-025, `docs/arch/telas.md` §17.11.12) ───
    # Os horários REAIS de cada passo — "log para auditoria, coluna para
    # cálculo" (§3.7.7): o tempo real por porte (G8) e o deslocamento por
    # região (`docs/arch/roadmap.md` §8.10) são contas em massa, e o log de
    # eventos só guarda quem clicou. Nulos até o passo acontecer; o combinado
    # (`inicio`/`fim`) nunca muda por eles (§3.6.9).
    # "Chegou" não é status (§3.7.2 não tem esse estado): é `AGENDADO` com a
    # chegada gravada. "Começar banho" grava `inicio_real` e vai a
    # `EM_ANDAMENTO`; a conclusão grava `fim_real` e vai a `CONCLUIDO`.
    chegada_real = models.DateTimeField(null=True, blank=True)
    inicio_real = models.DateTimeField(null=True, blank=True)
    fim_real = models.DateTimeField(null=True, blank=True)
    # A conclusão é "orçamento fechado": dois campos, os dois opcionais
    # (`catalogo-servicos.md` §6.3.1). O peso é a MEDIÇÃO do pet shop, com
    # autor e horário no evento da conclusão — não edita o perfil (§4.5).
    # Nulo = não pesou. O `peso_kg` ao lado é o snapshot do que decidiu o preço,
    # e os dois não se misturam.
    peso_aferido_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    # *"O que foi feito"* — o registro técnico do tosador (§6.3). Vazio é
    # resposta legítima, como na observação do tutor. `db_default` e não só
    # `default`: o DEFAULT fica no banco, e o INSERT de quem não conhece a
    # coluna (o código velho na janela do deploy, um INSERT à mão) não quebra.
    registro_tecnico = models.TextField(blank=True, default="", db_default="")
    # ─── O deslize da fila (T-026, `notificacoes.md` §6.4 · `marca-identidade.md` §7.1) ───
    # O que o operador somou com *"Vai atrasar no trajeto?"* (+15 · +30 · +45)
    # na chegada deste cliente. É ENTRADA do cálculo do `inicio_previsto` — a
    # varredura recalcula o previsto a cada minuto e, sem esta coluna, apagaria
    # o toque. Nunca mexe no combinado (§3.6.9). Zero = ninguém tocou;
    # `db_default` pelo mesmo motivo do `registro_tecnico`.
    atraso_trajeto_minutos = models.PositiveSmallIntegerField(default=0, db_default=0)

    objects = QuerySetDoAgendamento.as_manager()

    class Meta:
        verbose_name = "agendamento"
        verbose_name_plural = "agendamentos"
        constraints = [
            # §10.2 — índice PARCIAL: só agendamento ativo ocupa recurso.
            # DEFERRABLE INITIALLY DEFERRED porque o recurso é remanejável: a
            # troca de dois profissionais (ou duas vans) passa por um estado
            # intermediário sobreposto dentro da mesma transação. Na CRIAÇÃO o
            # serviço roda `SET CONSTRAINTS ALL IMMEDIATE` (§10.8 D1, §10.9);
            # os nomes são explícitos porque o remanejo (E2.5) e os testes
            # os usam.
            ExclusionConstraint(
                name="profissional_sem_sobreposicao",
                expressions=[
                    ("profissional", RangeOperators.EQUAL),
                    (TsTzRange("inicio", "fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=Q(status__in=STATUS_ATIVOS),
                deferrable=Deferrable.DEFERRED,
            ),
            ExclusionConstraint(
                name="van_sem_sobreposicao",
                expressions=[
                    ("van", RangeOperators.EQUAL),
                    (TsTzRange("inicio", "fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=Q(status__in=STATUS_ATIVOS),
                deferrable=Deferrable.DEFERRED,
            ),
            # §10.8 D1 — fecha o furo do nulo: `WITH =` não compara NULL.
            models.CheckConstraint(
                condition=Exact(NumNonNulls("profissional", "van"), Value(1)),
                name="agendamento_um_recurso",
            ),
            # §10.2 — a parada anda com a van: nula no fixo, preenchida no móvel.
            # Renderiza `(van_id IS NULL) = (parada_movel_id IS NULL)`, literalmente.
            models.CheckConstraint(
                condition=Exact(IsNull(F("van"), True), IsNull(F("parada_movel"), True)),
                name="agendamento_van_com_parada",
                violation_error_message="Agendamento de móvel tem van e parada; de fixo não tem nenhuma das duas.",
            ),
            models.CheckConstraint(
                condition=Q(fim__gt=F("inicio")),
                name="agendamento_fim_depois_inicio",
            ),
            # Peso zero ou negativo seria um "pesei" que nenhuma balança dá —
            # e é esse número que a plataforma vai aplicar no perfil (§4.5).
            models.CheckConstraint(
                condition=Q(peso_aferido_kg__isnull=True) | Q(peso_aferido_kg__gt=0),
                name="agendamento_peso_aferido_positivo",
                violation_error_message="O peso aferido, quando informado, é maior que zero.",
            ),
        ]

    def __str__(self):
        return f"{self.pet} · {self.inicio:%d/%m %H:%M} ({self.get_status_display()})"


# §3.4.9 — o vocabulário é o de `catalogo`, não um segundo enum: o modo do item
# é o modo EFETIVO que `compor()` resolveu. `NAO_OFERECE` não entra — carrinho
# com célula `NAO_OFERECE` é recusado antes (R1), e o que nunca deve existir na
# tabela não pertence aos choices. A direção do import é a permitida
# (`agendamentos → catalogo`), nunca o inverso.
MODOS_DO_ITEM = [PrecoServico.Modo.COBRADO, PrecoServico.Modo.INCLUSO]
CHOICES_DO_ITEM = [(modo.value, modo.label) for modo in MODOS_DO_ITEM]


class QuerySetDoItemAgendamento(QuerySetComDono):
    """Como `QuerySetDoAgendamento`, um join a mais: o item só tem
    `agendamento_id`, sem `fornecedor_id` denormalizado (§3.4.8)."""

    campo_empresa = "agendamento__reserva__fornecedor__empresa_id"
    campo_fornecedor = "agendamento__reserva__fornecedor_id"


class ItemAgendamento(ModeloImutavel):
    """§3.6.2, §3.6.3 — uma linha por serviço do carrinho, congelada.

    `ModeloImutavel` porque isto é passado (§3.6.1): a única porta de escrita é
    `criar_reserva`, e o Admin é só leitura. Congelar só o total quebraria
    quatro coisas — comprovante, contestação, relatório por serviço e "repetir o
    último atendimento" —, e é por causa das duas últimas que a FK para
    `Servico` fica ao lado do `nome` copiado (§4.7: snapshot E FK, nunca um só
    dos dois).

    ⬜ O trigger append-only (§10.10, decisão 1) fica para quando existir
    caminho de escrita — ajuste de valor, step 2 (§8.4). Hoje não há o que ele
    barre.
    """

    # PROTECT nos dois: o agendamento é registro financeiro e permanece (§16.4);
    # o serviço da plataforma sai de circulação por `ativo=False`, nunca por
    # DELETE (mesmo motivo de `ItemCatalogo.servico`).
    agendamento = models.ForeignKey(Agendamento, on_delete=models.PROTECT, related_name="itens")
    servico = models.ForeignKey("catalogo.Servico", on_delete=models.PROTECT, related_name="itens_agendamento")
    nome = models.CharField(max_length=60)
    preco_centavos = models.PositiveIntegerField()
    duracao_minutos = models.PositiveSmallIntegerField()
    modo = models.CharField(max_length=7, choices=CHOICES_DO_ITEM)

    objects = QuerySetDoItemAgendamento.as_manager()

    class Meta:
        # A ordem do carrinho é a ordem em que as linhas entraram — sem isto o
        # Postgres não promete ordem nenhuma, e o comprovante embaralharia entre
        # duas leituras da mesma reserva.
        ordering = ["id"]
        verbose_name = "item do agendamento"
        verbose_name_plural = "itens do agendamento"
        constraints = [
            # `preco_centavos >= 0` já vem do próprio PositiveIntegerField
            # (CHECK inline do Postgres) — sem constraint nomeada redundante.
            models.CheckConstraint(
                condition=Q(modo__in=MODOS_DO_ITEM),
                name="item_agendamento_modo_valido",
                violation_error_message="NAO_OFERECE nunca vira linha de agendamento.",
            ),
            # §3.4.9 — a invariante do modo EFETIVO, literalmente:
            # `(modo = 'INCLUSO') = (preco_centavos = 0)`. Mesmo idioma de
            # `agendamento_van_com_parada`. Fecha os dois furos de uma vez: a
            # tela nunca escreve "Incluso" em cima de um preço, e item cobrado
            # nunca sai de graça sem que alguém tenha decidido isso.
            models.CheckConstraint(
                condition=Exact(
                    Exact(F("modo"), Value(PrecoServico.Modo.INCLUSO)),
                    Exact(F("preco_centavos"), Value(0)),
                ),
                name="item_agendamento_incluso_e_preco_zero",
                violation_error_message="Item INCLUSO custa zero; item COBRADO custa mais que zero.",
            ),
            models.CheckConstraint(
                condition=Q(duracao_minutos__gt=0),
                name="item_agendamento_duracao_positiva",
            ),
            # A recusa R6 de `compor()` ("entrou duas vezes no carrinho") com o
            # backstop no banco — §4.19.
            models.UniqueConstraint(
                fields=["agendamento", "servico"],
                name="item_agendamento_servico_unico",
            ),
        ]

    def __str__(self):
        return f"{self.nome} ({self.get_modo_display()})"
