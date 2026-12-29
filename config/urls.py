"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from agendamentos import views as agendamentos_views
from agendamentos import (
    views_avaliacao,
    views_backoffice,
    views_busca,
    views_cancelar,
    views_em_aberto,
    views_equipe,
    views_fechamento,
    views_motorista,
    views_pedido,
    views_taxi_dog,
    views_vagas,
)
from catalogo import views as catalogo_views
from contas import views as contas_views
from contas import views_conta
from contas import views_legais, views_minha_conta
from financeiro import views as financeiro_views
from financeiro import views_plataforma
from fornecedores import views as fornecedores_views
from fornecedores import views_cadastro
from fornecedores import views_chave_pix, views_dados
from nucleo import views as nucleo_views
from pets import views as pets_views

# T-075 — o operador que abre uma tela do dono vê o aviso N5 com o menu dele (§16.2).
handler403 = nucleo_views.sem_acesso
# T-077 — páginas de erro (`docs/arch/telas.md` §17.11.20).
handler404 = nucleo_views.nao_encontrada
handler500 = nucleo_views.erro_do_servidor

urlpatterns = [
    path('', nucleo_views.inicio, name='inicio'),
    path('entrar/', views_conta.Entrar.as_view(), name='entrar'),
    path('criar-conta/', views_conta.criar_conta, name='criar_conta'),
    path('entrar/esqueci-a-senha/', views_conta.esqueci_a_senha, name='esqueci_a_senha'),
    path('entrar/esqueci-a-senha/enviado/', views_conta.link_enviado, name='link_enviado'),
    path('entrar/senha-nova/<uidb64>/<token>/', views_conta.SenhaNova.as_view(), name='senha_nova'),
    path('entrar/senha-nova/salva/', views_conta.SenhaNovaSalva.as_view(), name='senha_nova_salva'),
    path('sair/', auth_views.LogoutView.as_view(), name='sair'),
    # T-070 — o autocadastro do fornecedor (§17.11.19 A). Sem id na rota: o cadastro é o do usuário logado.
    path('para-pet-shops/', views_cadastro.para_pet_shops, name='para_pet_shops'),
    path('para-pet-shops/cadastro/', views_cadastro.cadastro_fornecedor, name='cadastro_fornecedor'),
    path('para-pet-shops/cadastro/conta/', views_cadastro.cadastro_conta, name='cadastro_conta'),
    path('para-pet-shops/cadastro/empresa/', views_cadastro.cadastro_empresa, name='cadastro_empresa'),
    path('para-pet-shops/cadastro/onde-atende/', views_cadastro.cadastro_onde_atende, name='cadastro_onde_atende'),
    path('para-pet-shops/cadastro/equipe/', views_cadastro.cadastro_equipe, name='cadastro_equipe'),
    path(
        'para-pet-shops/cadastro/equipe/pessoas/<uuid:pessoa_uuid>/',
        views_cadastro.cadastro_editar_pessoa,
        name='cadastro_editar_pessoa',
    ),
    path('para-pet-shops/cadastro/equipe/vans/<uuid:van_uuid>/', views_cadastro.cadastro_editar_van, name='cadastro_editar_van'),
    path('para-pet-shops/cadastro/catalogo/', views_cadastro.cadastro_catalogo, name='cadastro_catalogo'),
    path('para-pet-shops/cadastro/horarios/', views_cadastro.cadastro_horarios, name='cadastro_horarios'),
    path('para-pet-shops/cadastro/chave-pix/', views_cadastro.cadastro_chave_pix, name='cadastro_chave_pix'),
    path('para-pet-shops/cadastro/revisar/', views_cadastro.cadastro_revisar, name='cadastro_revisar'),
    path('para-pet-shops/cadastro/cancelar-envio/', views_cadastro.cadastro_cancelar_envio, name='cadastro_cancelar_envio'),
    path('painel/agenda/', fornecedores_views.agenda_do_dia, name='agenda_do_dia'),
    path('painel/resultado/', financeiro_views.resultado, name='resultado_do_mes'),
    path('painel/resultado/relatorio/', financeiro_views.relatorio, name='relatorio'),
    path('painel/fechar-o-dia/', views_fechamento.fechar_o_dia, name='fechar_o_dia'),
    path('painel/fechamentos/<uuid:fechamento_uuid>/', views_fechamento.fechamento, name='fechamento'),
    path(
        'painel/devolver-pelo-pix/<slug:motivo>/<uuid:chave>/devolvi-o-pix/',
        views_fechamento.devolvi_o_pix,
        name='devolvi_o_pix',
    ),
    path('painel/confiabilidade/', views_fechamento.minha_confiabilidade, name='minha_confiabilidade'),
    path('painel/custos/', financeiro_views.custos, name='custos'),
    path('painel/custos/novo/', financeiro_views.custo_novo, name='custo_novo'),
    path('painel/custos/<uuid:custo_uuid>/', financeiro_views.custo_editar, name='custo_editar'),
    path('painel/custos/<uuid:custo_uuid>/parar/', financeiro_views.custo_parar, name='custo_parar'),
    path('painel/custos/<uuid:custo_uuid>/apagar/', financeiro_views.custo_apagar, name='custo_apagar'),
    path('painel/vagas/', views_vagas.vagas_e_horarios, name='vagas_e_horarios'),
    path('painel/vagas/roteiro/', views_vagas.salvar_roteiro, name='vagas_salvar_roteiro'),
    path('painel/vagas/dia/', views_vagas.salvar_vaga, name='vagas_salvar_vaga'),
    path('painel/horarios/loja/', views_vagas.salvar_horario_da_loja, name='horarios_salvar_loja'),
    path('painel/horarios/fechar/', views_vagas.fechar_horario, name='horarios_fechar'),
    path('painel/taxi-dog/', views_taxi_dog.taxi_dog, name='taxi_dog'),
    path('painel/taxi-dog/viagens/', views_taxi_dog.nova_viagem, name='taxi_dog_nova_viagem'),
    path(
        'painel/taxi-dog/viagens/<uuid:viagem_uuid>/pets/',
        views_taxi_dog.viagem_adicionar_pet,
        name='taxi_dog_adicionar_pet',
    ),
    path(
        'painel/taxi-dog/viagens/<uuid:viagem_uuid>/desfazer/',
        views_taxi_dog.viagem_desfazer,
        name='taxi_dog_desfazer_viagem',
    ),
    path(
        'painel/taxi-dog/viagens/<uuid:viagem_uuid>/trocar/',
        views_taxi_dog.viagem_trocar,
        name='taxi_dog_trocar',
    ),
    path('painel/taxi-dog/paradas/<uuid:parada_uuid>/tirar/', views_taxi_dog.parada_tirar, name='taxi_dog_tirar_pet'),
    path('painel/taxi-dog/paradas/<uuid:parada_uuid>/ligar/', views_taxi_dog.parada_ligar, name='taxi_dog_ligar'),
    path(
        'painel/taxi-dog/ligacoes/<uuid:tentativa_uuid>/resposta/',
        views_taxi_dog.ligacao_resposta,
        name='taxi_dog_resposta_ligacao',
    ),
    path(
        'painel/taxi-dog/paradas/<uuid:parada_uuid>/busca-nao-realizada/',
        views_taxi_dog.parada_busca_nao_realizada,
        name='taxi_dog_busca_nao_realizada',
    ),
    path(
        'painel/taxi-dog/paradas/<uuid:parada_uuid>/problema-nosso/',
        views_taxi_dog.parada_problema_nosso,
        name='taxi_dog_problema_nosso',
    ),
    path(
        'painel/taxi-dog/buscas/<uuid:busca_uuid>/mandar-de-novo/',
        views_taxi_dog.busca_mandar_de_novo,
        name='taxi_dog_mandar_de_novo',
    ),
    path(
        'painel/taxi-dog/buscas/<uuid:busca_uuid>/nao-consigo-voltar/',
        views_taxi_dog.busca_nao_consigo_voltar,
        name='taxi_dog_nao_consigo_voltar',
    ),
    path('painel/motorista/', views_motorista.motorista, name='motorista'),
    path('painel/motorista/viagens/<uuid:viagem_uuid>/', views_motorista.motorista_viagem, name='motorista_viagem'),
    path(
        'painel/motorista/paradas/<uuid:parada_uuid>/a-caminho/',
        views_motorista.motorista_a_caminho,
        name='motorista_a_caminho',
    ),
    path('painel/motorista/paradas/<uuid:parada_uuid>/cheguei/', views_motorista.motorista_cheguei, name='motorista_cheguei'),
    path('painel/motorista/paradas/<uuid:parada_uuid>/saida/', views_motorista.motorista_saida, name='motorista_saida'),
    path(
        'painel/motorista/paradas/<uuid:parada_uuid>/ninguem-em-casa/',
        views_motorista.motorista_ninguem_em_casa,
        name='motorista_ninguem_em_casa',
    ),
    path(
        'painel/motorista/viagens/<uuid:viagem_uuid>/mudou/<uuid:agendamento_uuid>/',
        views_motorista.motorista_mudanca_vista,
        name='motorista_mudanca_vista',
    ),
    path('painel/motorista/viagens/<uuid:viagem_uuid>/atrasar/', views_motorista.motorista_atrasar, name='motorista_atrasar'),
    path('painel/catalogo/', catalogo_views.servicos_e_precos, name='catalogo_servicos'),
    path('painel/catalogo/tabela/', catalogo_views.tabela, name='catalogo_tabela'),
    path('painel/catalogo/o-que-atendo/', catalogo_views.o_que_atendo, name='catalogo_o_que_atendo'),
    path('painel/catalogo/o-que-atendo/onde-atende/', catalogo_views.onde_atende, name='catalogo_onde_atende'),
    path(
        'painel/agenda/reservas/<uuid:reserva_uuid>/recebi-o-pix/',
        fornecedores_views.recebi_o_pix,
        name='agenda_recebi_o_pix',
    ),
    path(
        'painel/agenda/reservas/<uuid:reserva_uuid>/cancelar-por-falta-de-pagamento/',
        fornecedores_views.cancelar_falta_de_pagamento,
        name='agenda_cancelar_falta_de_pagamento',
    ),
    path('painel/agenda/atendimentos/<uuid:agendamento_uuid>/chegou/', fornecedores_views.fila_chegou, name='fila_chegou'),
    path('painel/agenda/atendimentos/<uuid:agendamento_uuid>/comecar/', fornecedores_views.fila_comecar, name='fila_comecar'),
    path('painel/agenda/atendimentos/<uuid:agendamento_uuid>/concluir/', fornecedores_views.fila_concluir, name='fila_concluir'),
    path(
        'painel/agenda/atendimentos/<uuid:agendamento_uuid>/nao-compareceu/',
        fornecedores_views.fila_nao_compareceu,
        name='fila_nao_compareceu',
    ),
    path('painel/agenda/atendimentos/<uuid:agendamento_uuid>/encerrar/', views_em_aberto.encerrar, name='fila_encerrar'),
    path('painel/agenda/atendimentos/<uuid:agendamento_uuid>/remanejar/', fornecedores_views.fila_remanejar, name='fila_remanejar'),
    path('painel/agenda/atendimentos/<uuid:agendamento_uuid>/consultar/', fornecedores_views.fila_consultar, name='fila_consultar'),
    path('painel/configuracoes/', fornecedores_views.configuracoes, name='configuracoes'),
    path('painel/chave-pix/', views_chave_pix.chave_pix, name='painel_chave_pix'),
    path('painel/dados/', views_dados.dados_do_pet_shop, name='dados_do_pet_shop'),
    path('painel/dados/empresa/', views_dados.dados_empresa, name='dados_empresa'),
    path('painel/dados/endereco/', views_dados.dados_endereco, name='dados_endereco'),
    path('painel/dados/equipe/nova/', views_dados.dados_pessoa, name='dados_pessoa_nova'),
    path('painel/dados/equipe/<uuid:pessoa_uuid>/', views_dados.dados_pessoa, name='dados_pessoa'),
    path('painel/dados/equipe/<uuid:pessoa_uuid>/remover/', views_dados.dados_remover_pessoa, name='dados_remover_pessoa'),
    path('painel/dados/vans/nova/', views_dados.dados_van, name='dados_van_nova'),
    path('painel/dados/vans/<uuid:van_uuid>/', views_dados.dados_van, name='dados_van'),
    path('painel/dados/vans/<uuid:van_uuid>/remover/', views_dados.dados_remover_van, name='dados_remover_van'),
    path('painel/dados/logins/novo/', views_dados.login_novo, name='dados_login_novo'),
    path('painel/dados/logins/<uuid:usuario_uuid>/senha/', views_dados.login_senha, name='dados_login_senha'),
    path('painel/dados/logins/<uuid:usuario_uuid>/desativar/', views_dados.login_desativar, name='dados_login_desativar'),
    path('painel/dados/logins/<uuid:usuario_uuid>/reativar/', views_dados.login_reativar, name='dados_login_reativar'),
    path('painel/agenda/vans/<uuid:van_uuid>/transito/', fornecedores_views.fila_transito, name='fila_transito'),
    path('painel/agenda/vans/<uuid:van_uuid>/atrasar/', fornecedores_views.fila_atrasar, name='fila_atrasar'),
    path('painel/agenda/vans/<uuid:van_uuid>/equipe/', fornecedores_views.fila_equipe, name='fila_equipe'),
    path('pets/novo/', pets_views.cadastro_pet, name='cadastro_pet'),
    path('pets/porte/', pets_views.porte_do_peso, name='porte_do_peso'),
    path('pets/<uuid:pet_uuid>/', pets_views.editar_pet, name='editar_pet'),
    path('pets/<uuid:pet_uuid>/faleceu/', pets_views.pet_faleceu, name='pet_faleceu'),
    path('pets/<uuid:pet_uuid>/desfazer/', pets_views.pet_desfazer, name='pet_desfazer'),
    path('busca/', agendamentos_views.busca, name='busca'),
    path('busca/regiao/', agendamentos_views.escolher_regiao, name='busca_regiao'),
    path('fornecedores/<uuid:fornecedor_uuid>/carrinho/', agendamentos_views.carrinho, name='carrinho'),
    path('fornecedores/<uuid:fornecedor_uuid>/carrinho/pets/', agendamentos_views.carrinho_adicionar_pet, name='carrinho_adicionar_pet'),
    path('fornecedores/<uuid:fornecedor_uuid>/carrinho/pets/<uuid:pet_uuid>/', agendamentos_views.carrinho_pet, name='carrinho_pet'),
    path(
        'fornecedores/<uuid:fornecedor_uuid>/carrinho/pets/<uuid:pet_uuid>/remover/',
        agendamentos_views.carrinho_remover_pet,
        name='carrinho_remover_pet',
    ),
    path(
        'fornecedores/<uuid:fornecedor_uuid>/carrinho/ida-e-volta/',
        agendamentos_views.carrinho_ida_e_volta,
        name='carrinho_ida_e_volta',
    ),
    path(
        'fornecedores/<uuid:fornecedor_uuid>/carrinho/endereco/',
        agendamentos_views.carrinho_endereco,
        name='carrinho_endereco',
    ),
    path(
        'fornecedores/<uuid:fornecedor_uuid>/carrinho/endereco/novo/',
        agendamentos_views.carrinho_endereco_novo,
        name='carrinho_endereco_novo',
    ),
    path('fornecedores/<uuid:fornecedor_uuid>/horario/', agendamentos_views.escolher_horario, name='escolher_horario'),
    path('fornecedores/<uuid:fornecedor_uuid>/confirmar/', agendamentos_views.confirmar, name='confirmar'),
    path(
        'fornecedores/<uuid:fornecedor_uuid>/carrinho/agendar/',
        agendamentos_views.carrinho_agendar,
        name='carrinho_agendar',
    ),
    path('reservas/<uuid:reserva_uuid>/', agendamentos_views.reserva_criada, name='reserva_criada'),
    path('conta/', views_minha_conta.minha_conta, name='minha_conta'),
    path('conta/nome/', views_minha_conta.editar_nome, name='editar_nome'),
    path('conta/celular/', views_minha_conta.editar_celular, name='editar_celular'),
    path('conta/email/', views_minha_conta.editar_email, name='editar_email'),
    path('conta/senha/', views_minha_conta.trocar_senha, name='trocar_senha'),
    # T-042 — excluir a conta (anonimiza, `docs/arch/seguranca-lgpd.md` §16.4.1).
    path('conta/excluir/', views_minha_conta.excluir_conta, name='excluir_conta'),
    # T-086: a lista de endereços foi para Minha conta; o endereço antigo leva até ela.
    path('conta/enderecos/', RedirectView.as_view(pattern_name='minha_conta'), name='enderecos'),
    path('conta/enderecos/novo/', contas_views.endereco_novo, name='endereco_novo'),
    path('conta/enderecos/<uuid:endereco_uuid>/', contas_views.endereco_editar, name='endereco_editar'),
    path('conta/enderecos/<uuid:endereco_uuid>/apagar/', contas_views.endereco_apagar, name='endereco_apagar'),
    path('conta/enderecos/<uuid:endereco_uuid>/padrao/', contas_views.endereco_padrao, name='endereco_padrao'),
    path('meus-agendamentos/', agendamentos_views.meus_agendamentos, name='meus_agendamentos'),
    path('meus-agendamentos/<uuid:reserva_uuid>/', agendamentos_views.meu_agendamento, name='meu_agendamento'),
    # T-033 — cancelar, remarcar e a consulta por atraso (§17.11.16).
    path('meus-agendamentos/<uuid:reserva_uuid>/cancelar/', views_cancelar.cancelar_reserva, name='cancelar_reserva'),
    path('meus-agendamentos/<uuid:reserva_uuid>/remarcar/', views_cancelar.remarcar_reserva, name='remarcar_reserva'),
    path('meus-agendamentos/<uuid:reserva_uuid>/outro-horario/', views_fechamento.outro_horario, name='outro_horario'),
    path(
        'meus-agendamentos/<uuid:reserva_uuid>/atraso/',
        views_cancelar.atraso_no_atendimento,
        name='atraso_no_atendimento',
    ),
    path(
        'meus-agendamentos/pets/<uuid:agendamento_uuid>/avaliar/',
        views_avaliacao.avaliar_atendimento,
        name='avaliar_atendimento',
    ),
    path(
        'meus-agendamentos/pets/<uuid:agendamento_uuid>/nao-comparecimento/',
        views_avaliacao.contestar_nao_comparecimento,
        name='contestar_nao_comparecimento',
    ),
    path('remarcacao/<uuid:pedido_uuid>/', views_pedido.escolher_outro_horario, name='escolher_outro_horario'),
    path('busca-nao-realizada/<uuid:busca_uuid>/', views_busca.busca_nao_realizada, name='busca_nao_realizada'),
    path(
        'busca-nao-realizada/<uuid:busca_uuid>/remarcar-sem-taxi-dog/',
        views_busca.remarcar_sem_taxi_dog_view,
        name='busca_remarcar_sem_taxi_dog',
    ),
    path('equipe/confirmar-senha/', views_conta.confirmar_senha_da_equipe, name='equipe_confirmar_senha'),
    path('equipe/', views_equipe.visao_geral, name='equipe'),
    path('equipe/pix/', views_equipe.pix, name='equipe_pix'),
    path('equipe/clientes/', views_equipe.clientes, name='equipe_clientes'),
    path('equipe/clientes/<uuid:cliente_uuid>/', views_backoffice.ficha_do_cliente, name='equipe_ficha_do_cliente'),
    path('equipe/demanda/', views_equipe.demanda, name='equipe_demanda'),
    path('equipe/mensagens/', views_equipe.mensagens, name='equipe_mensagens'),
    # T-072 — o back-office da dona (§17.11.19 D, E): as ações.
    path('equipe/cadastros/', views_backoffice.cadastros, name='equipe_cadastros'),
    path('equipe/mudancas/', views_backoffice.mudancas_pendentes, name='equipe_mudancas'),
    path('equipe/fornecedores/', views_backoffice.fornecedores, name='equipe_fornecedores'),
    path('equipe/fornecedores/<uuid:fornecedor_uuid>/', views_backoffice.ficha, name='equipe_ficha'),
    path('equipe/fornecedores/<uuid:fornecedor_uuid>/aprovar/', views_backoffice.aprovar, name='equipe_aprovar'),
    path('equipe/fornecedores/<uuid:fornecedor_uuid>/recusar/', views_backoffice.recusar, name='equipe_recusar'),
    path('equipe/fornecedores/<uuid:fornecedor_uuid>/pausar/', views_backoffice.pausar, name='equipe_pausar'),
    path('equipe/fornecedores/<uuid:fornecedor_uuid>/reativar/', views_backoffice.reativar, name='equipe_reativar'),
    path(
        'equipe/fornecedores/<uuid:fornecedor_uuid>/mudancas/<slug:nome_da_mudanca>/<slug:decisao>/',
        views_backoffice.decidir_mudanca,
        name='equipe_decidir_mudanca',
    ),
    path('equipe/link-de-senha/', views_backoffice.link_de_senha, name='equipe_link_de_senha'),
    # T-074 — custos da plataforma, só com a permissão "ver custos da plataforma".
    path('equipe/custos/', views_plataforma.custos, name='equipe_custos'),
    path('equipe/custos/novo/', views_plataforma.custo_novo, name='equipe_custo_novo'),
    path('equipe/custos/<uuid:custo_uuid>/', views_plataforma.custo_editar, name='equipe_custo_editar'),
    path('equipe/custos/<uuid:custo_uuid>/parar/', views_plataforma.custo_parar, name='equipe_custo_parar'),
    path('equipe/custos/<uuid:custo_uuid>/apagar/', views_plataforma.custo_apagar, name='equipe_custo_apagar'),
    # T-079 — as páginas legais (públicas) e a tela de novo aceite (§17.11.21).
    path('termos-de-uso/', views_legais.termos_de_uso, name='termos_de_uso'),
    path('termos-para-pet-shops/', views_legais.termos_para_pet_shops, name='termos_para_pet_shops'),
    path('politica-de-privacidade/', views_legais.politica_de_privacidade, name='politica_de_privacidade'),
    path('aceite/', views_legais.novo_aceite, name='novo_aceite'),
    path('health/', nucleo_views.health, name='health'),
    path('demonstracao/erro/', nucleo_views.erro_controlado, name='erro_controlado'),
    # T-041: o login do Admin com o limite do "Entrar" — antes do `admin.site.urls`.
    path('admin/login/', views_conta.entrar_no_admin),
    path('admin/', admin.site.urls),
]
