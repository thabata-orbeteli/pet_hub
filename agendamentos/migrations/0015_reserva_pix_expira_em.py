# T-067 (A37) — o prazo do Pix congelado na reserva (decisão da Thábata, 11/12/2026).
#
# Sem operação destrutiva: a coluna nasce anulável, as reservas que já existem
# recebem o prazo que valia quando foram criadas (criado_em + 20 min, o
# `PIX_PRAZO_MINUTOS` de sempre — o valor está no SQL de propósito: migration não
# lê parâmetro de hoje), e só então vira NOT NULL.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("agendamentos", "0014_parada_movel_fechada_pelo_roteiro"),
    ]

    operations = [
        migrations.AddField(
            model_name="reserva",
            name="pix_expira_em",
            field=models.DateTimeField(editable=False, null=True, verbose_name="Pix vale até"),
        ),
        migrations.RunSQL(
            sql="UPDATE agendamentos_reserva SET pix_expira_em = criado_em + interval '20 minutes' "
            "WHERE pix_expira_em IS NULL;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.AlterField(
            model_name="reserva",
            name="pix_expira_em",
            field=models.DateTimeField(editable=False, verbose_name="Pix vale até"),
        ),
        migrations.AddConstraint(
            model_name="reserva",
            constraint=models.CheckConstraint(
                condition=models.Q(("pix_expira_em__gt", models.F("criado_em"))),
                name="reserva_pix_expira_depois_da_criacao",
            ),
        ),
    ]
