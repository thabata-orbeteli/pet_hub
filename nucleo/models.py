import uuid

from django.db import models


class ModeloBase(models.Model):
    """Base abstrata para todo model de domínio (§4.2, §4.3).

    A PK continua sendo o `id` inteiro do Django — o `uuid` é identificador
    PÚBLICO, nunca chave estrangeira. UUID como PK espalharia 16 bytes
    aleatórios por toda FK do sistema; o `id` mantém join rápido, índice
    pequeno e inserção sequencial. `unique=True` já cria o índice do uuid,
    sem precisar de `db_index` separado.
    """

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ModeloImutavel(models.Model):
    """Base abstrata para registro append-only — nunca UPDATE, nunca DELETE
    (`MovimentoFinanceiro` §14.2, `AgendamentoEvento` §3.7.5).

    Sem `atualizado_em` de propósito: dar essa coluna a um registro que
    nunca é atualizado seria oferecer um campo que mente por desenho. A
    imutabilidade é estrutural, não uma promessa em comentário.
    """

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True
