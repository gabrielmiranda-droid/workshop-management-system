# Sistema de Gerenciamento de Oficina Mecanica

Este projeto e uma aplicacao web em Flask para gerenciamento de oficina mecanica com foco em portfolio. O sistema possui autenticacao administrativa, persistencia em SQLite, CRUD completo, controle de pecas e estoque, relatorios gerenciais e agora um fluxo mais realista para separar **orcamento** de **servico executado**.

## Diferenca Entre Orcamento e Servico

O sistema agora trabalha com dois fluxos distintos:

### Fluxo A: Gerar orcamento

Use este fluxo quando o cliente ainda esta analisando a proposta.

- o orcamento e salvo separadamente
- o status inicial e `em_aberto`
- o estoque **nao** e consumido nesse momento
- o orcamento pode ser aprovado, recusado, editado ou convertido depois

### Fluxo B: Registrar servico direto

Use este fluxo quando o cliente ja aprovou a execucao no momento do atendimento.

- o servico e registrado imediatamente
- as pecas utilizadas sao baixadas do estoque no mesmo momento
- o valor total e calculado automaticamente

## Principais Modulos

- Login administrativo com autenticacao por sessao
- Dashboard com indicadores operacionais, financeiros e de orcamentos
- Cadastro, edicao e exclusao de clientes
- Cadastro, edicao e exclusao de veiculos
- Cadastro, edicao e exclusao de servicos
- Sistema de pecas e estoque
- Gestao completa de orcamentos
- Relatorios de servicos, pecas, estoque e conversao de orcamentos

## Fluxo de Orcamentos

O modulo de orcamentos permite:

- gerar orcamento sem criar servico automaticamente
- salvar orcamento com status `em_aberto`
- aprovar orcamento
- recusar orcamento
- converter orcamento em servico
- excluir orcamento quando apropriado
- acompanhar observacoes internas e follow-up

Status suportados:

- `em_aberto`
- `aprovado`
- `recusado`
- `convertido_em_servico`

## Pecas, Estoque e Consumo

O modulo de pecas permite:

- cadastrar peca
- editar peca
- excluir peca
- listar pecas
- buscar peca por nome
- acompanhar estoque atual
- visualizar alertas de estoque baixo

### Regra de estoque

- Ao criar um **orcamento**, o estoque nao e consumido.
- Ao registrar um **servico direto**, o estoque e consumido imediatamente.
- Ao **converter um orcamento em servico**, o sistema valida o estoque e consome as pecas somente nessa etapa.
- Se o estoque for insuficiente, a conversao e bloqueada com mensagem amigavel.

## Como o Orcamento e Calculado

O valor total do orcamento segue a formula:

```text
valor_total = soma_das_pecas + valor_da_mao_de_obra
```

Onde:

- `soma_das_pecas` = soma dos subtotais das pecas selecionadas
- `valor_da_mao_de_obra` = valor informado para o trabalho

Na visualizacao do orcamento, o sistema apresenta:

- dados do cliente
- dados do veiculo
- descricao do servico
- pecas utilizadas
- quantidade
- preco unitario
- subtotal por peca
- valor da mao de obra
- valor total final
- observacoes internas

## Estrutura do Projeto

```text
workshop_system/
├── __init__.py
├── auth.py
├── client.py
├── main.py
├── orcamentos.py
├── parts.py
├── service.py
├── storage.py
├── validators.py
├── vehicle.py
├── static/
│   └── css/
│       └── style.css
├── templates/
│   ├── base.html
│   ├── clientes.html
│   ├── dashboard.html
│   ├── estoque.html
│   ├── historico_servicos.html
│   ├── login.html
│   ├── novo_orcamento.html
│   ├── orcamento.html
│   ├── orcamentos.html
│   ├── pecas.html
│   ├── relatorios.html
│   ├── servicos.html
│   ├── veiculos.html
│   └── visualizar_orcamento.html
└── data/
    ├── workshop.db
    ├── clients.json
    ├── vehicles.json
    └── services.json
requirements.txt
run.py
```

## Tecnologias

- Python 3.10+
- Flask
- SQLite
- HTML5
- CSS3

## Instalacao

1. Crie um ambiente virtual, se desejar.
2. Instale as dependencias:

```bash
pip install -r requirements.txt
```

## Como Executar

1. Abra o terminal na raiz do projeto.
2. Execute:

```bash
python run.py
```

3. Abra no navegador:

```text
http://127.0.0.1:5000
```

## Acesso Inicial

O sistema cria automaticamente um administrador padrao no primeiro uso:

- Usuario: `admin`
- Senha: `admin123`

## Impressao de Orcamentos

Os orcamentos possuem uma pagina dedicada com layout profissional e botao **Imprimir orcamento**, preparada para impressao amigavel ao cliente.

## Persistencia de Dados

- O sistema utiliza `SQLite` como banco principal em `workshop_system/data/workshop.db`.
- Se existirem arquivos JSON antigos na pasta `workshop_system/data/`, os dados sao importados automaticamente na primeira inicializacao.

## Observacoes

- A arquitetura existente foi preservada e expandida sem remover os fluxos anteriores.
- O projeto reutiliza a autenticacao, a base SQLite, a camada de armazenamento, o dashboard e os relatorios ja existentes.
- O fluxo de oficina ficou mais fiel ao processo real de atendimento, separando claramente orcamento de servico executado.
