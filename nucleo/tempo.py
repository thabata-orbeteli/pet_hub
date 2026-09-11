from django.utils import timezone


def agora():
    """Fonte única do relógio do sistema (§4.3).

    Nenhum módulo do projeto chama `timezone.now()` nem `datetime.now()`
    direto — tudo passa por `nucleo.tempo.agora()`. As cinco regras que
    comparam o relógio (antecedência mínima de 30 min, tolerância de chegada
    de 15 min, expiração de pagamento de 20 min, deslize de fila de 20 min,
    atraso de fornecedor de 1h30) se congelam juntas num teste que faz
    `monkeypatch` só aqui, em vez de precisar congelar cada uma na mão.
    """
    return timezone.now()
