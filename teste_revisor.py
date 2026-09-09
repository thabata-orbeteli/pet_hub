def concluir_atendimento(reserva):
    mov = MovimentoFinanceiro.objects.get(reserva=reserva, tipo="CAPTURA")
    mov.tipo = "REPASSE"
    mov.save()

    comissao = round(reserva.valor_total_centavos * 0.10)
    MovimentoFinanceiro.objects.create(
        reserva=reserva, tipo="COMISSAO", parte="PLATAFORMA",
        valor_centavos=comissao,
    )

    reserva.status_pagamento = "PAGO"
    reserva.save()
