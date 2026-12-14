import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloBase
from regioes.model_fields import CampoCep


class Usuario(AbstractUser):
    # T-014 (regra da T-081, `architecture.md` §4.2): o identificador público do login —
    # é ele que vai no link de recuperação de senha, nunca a PK sequencial. O `Usuario`
    # herda do `AbstractUser`, não do `ModeloBase`, por isso o campo é próprio; mesma
    # definição do `ModeloBase.uuid`. Também serve à T-076 (logins da equipe).
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    class Meta(AbstractUser.Meta):
        constraints = [
            # T-014 (`docs/arch/telas.md` §17.11.8): o e-mail é a porta da recuperação de
            # senha — dois donos do mesmo e-mail e o link iria para os dois. Sem diferença
            # de maiúsculas, e só onde há e-mail: o login da equipe (`OPERADOR`) não tem
            # (§17.11.19 item 27). Índice parcial com o mesmo `WHERE` (migration-segura).
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="usuario_email_unico",
            ),
        ]


class PerfilCliente(ModeloBase):
    """Dados de quem contrata (§3.1). Orçamento fechado de campos (§4.10):
    `User` já cobre nome e e-mail. `telefone` é o único campo próprio porque
    é o canal inteiro do motor de notificação (M1–M4, chamada de taxi dog,
    chamada da fila) — sem ele nenhuma mensagem sai."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_cliente")
    # Só dígitos, DDD + 9 + oito números (`contas.conta_tutor.normalizar_celular`).
    telefone = models.CharField(max_length=20)

    class Meta:
        verbose_name = "tutor"
        verbose_name_plural = "tutores"
        constraints = [
            # T-014: uma conta por celular, sem exceção (§17.11.8) — a corrida de dois
            # cadastros pega aqui; o serviço confere antes para dar a mensagem certa.
            models.UniqueConstraint(fields=["telefone"], name="perfil_cliente_telefone_unico"),
        ]

    def __str__(self):
        return self.user.get_full_name() or self.user.get_username()


class Membro(ModeloBase):
    """Vínculo entre `User` e `Empresa` (§3.1). `fornecedor` nulo = acesso a
    todas as unidades."""

    class Papel(models.TextChoices):
        DONO = "DONO", "Dono"
        OPERADOR = "OPERADOR", "Operador"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membros")
    empresa = models.ForeignKey("fornecedores.Empresa", on_delete=models.CASCADE, related_name="membros")
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="membros",
    )
    papel = models.CharField(max_length=8, choices=Papel.choices)

    objects = QuerySetComDono.as_manager()

    class Meta:
        verbose_name = "membro da equipe"
        verbose_name_plural = "membros da equipe"
        constraints = [
            models.UniqueConstraint(fields=["user", "empresa"], name="membro_unico_por_user_empresa"),
        ]

    def __str__(self):
        return f"{self.user} @ {self.empresa} ({self.papel})"


class Endereco(ModeloBase):
    """Coleção do cliente (casa, trabalho) — §3.8.4. É o dado mais sensível
    do sistema (§16.3); a reserva guarda snapshot, nunca lê esta linha
    depois do fato (§4.7)."""

    # CASCADE: a reserva guarda snapshot do endereço (§3.6.10) — o histórico
    # não depende da linha viva.
    cliente = models.ForeignKey(PerfilCliente, on_delete=models.CASCADE, related_name="enderecos")
    cep = CampoCep()
    logradouro = models.CharField(max_length=200)
    numero = models.CharField(max_length=20)
    complemento = models.CharField(max_length=100, blank=True)
    # Texto, nunca FK (§3.8.4) — o ViaCEP devolve bairro vazio em cidade sem
    # codificação por logradouro, e não é usado para resolver região.
    bairro_texto = models.CharField(max_length=100, blank=True)
    # Derivada do CEP (regioes.services). NULA quando o CEP não cai em
    # nenhuma região curada — o cadastro do endereço não pode falhar por
    # isso, só significa que a plataforma não promete fornecedor ali (§3.8.2).
    regiao = models.ForeignKey(
        "regioes.Regiao",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="enderecos",
    )
    # §3.8.1 (T-062) — a `regiao` veio da escolha do tutor na lista de bairros da
    # cidade, não do ViaCEP (bairro fora da lista curada, vazio, ou ViaCEP fora do
    # ar). Para a montagem do taxi dog (T-030): o dono vê "bairro informado pelo
    # cliente". *"Meu bairro não está na lista"* NÃO grava a marca — fica a cidade.
    bairro_escolhido_pelo_tutor = models.BooleanField(default=False)
    # "Casa", "Trabalho" ou o nome que o tutor deu em "Outro"; vazio é sem apelido.
    apelido = models.CharField(max_length=50, blank=True)
    # O primeiro endereço salvo vira o padrão; a regra é de `contas.services`
    # (§3.8.4, `docs/arch/telas.md` §17.11.8).
    padrao = models.BooleanField(default=False)
    # NULOS no MVP — o sistema usa o centroide da região, nunca a coordenada
    # real do cliente (§16.3, §3.8.5).
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        verbose_name = "endereço"
        verbose_name_plural = "endereços"
        constraints = [
            # Índice parcial (skill migration-segura) — só um padrão por
            # cliente. NÃO é DEFERRABLE: trocar o padrão é duas instruções
            # (tira o antigo, depois marca o novo), nunca os dois `True` ao
            # mesmo tempo na mesma transação — diferente da agenda, que troca
            # dois recursos numa escrita só.
            models.UniqueConstraint(
                fields=["cliente"],
                condition=models.Q(padrao=True),
                name="endereco_padrao_unico_por_cliente",
            ),
        ]

    def __str__(self):
        return f"{self.logradouro}, {self.numero}"

    @property
    def cidade(self):
        """A cidade do endereço — a região, ou o pai dela quando é bairro. `None`
        sem região (CEP fora das regiões curadas, anterior à T-062)."""
        if self.regiao is None:
            return None
        return self.regiao.pai if self.regiao.pai_id is not None else self.regiao


class ContadorDeTentativas(ModeloBase):
    """O limite de tentativas (T-041, `docs/arch/seguranca-lgpd.md` §16.6, G52): uma linha
    por rota, chave e janela, com quantas tentativas já vieram. O incremento é um
    `INSERT … ON CONFLICT … DO UPDATE` só (`contas.limites`) — atômico no banco, sem
    Redis e sem dependência nova (decisão da Thábata, 13/12/2026).

    ⚠️ **Sem dado pessoal em claro** (§16.3): a `chave` é um HMAC (com a `SECRET_KEY`)
    do IP, do celular/e-mail digitado ou do login — dá para contar, não para ler. As
    linhas velhas saem na limpeza diária do worker (`contas.limites.limpar_contadores`).
    Não é histórico de ninguém: apagar não perde nada."""

    rota = models.CharField(max_length=20)
    chave = models.CharField(max_length=64)
    janela_inicio = models.DateTimeField()
    contagem = models.PositiveIntegerField(default=1)

    class Meta:
        verbose_name = "contador de tentativas"
        verbose_name_plural = "contadores de tentativas"
        constraints = [
            # O alvo do ON CONFLICT: o incremento depende dele para ser atômico.
            models.UniqueConstraint(fields=["rota", "chave", "janela_inicio"], name="contador_tentativas_unico"),
        ]
        indexes = [
            # A limpeza apaga "janela_inicio < X".
            models.Index(fields=["janela_inicio"], name="contador_tentativas_janela"),
        ]

    def __str__(self):
        return f"{self.rota} · {self.contagem} desde {self.janela_inicio:%d/%m %H:%M}"
