# ARCH — Sistema de Estoque do LabMAKER (IFRN/SGA)

## Sobre o projeto

Projeto acadêmico desenvolvido no IFRN, Campus São Gonçalo do Amarante, usando o framework Django. O ARCH organiza o estoque do LabMAKER, controlando o cadastro de itens, empréstimos, devoluções, perdas e o histórico de movimentações do laboratório, com acesso restrito a bolsistas, coordenadores de laboratório e demais usuários autorizados.

O projeto é dividido em aplicativos, cada um com uma responsabilidade própria:

| App | Responsabilidade |
| ------------ | ---------------------------------------------------------------------------------------------------------------- |
| usuarios | Cuida da autenticação e do cadastro de usuários moderadores |
| itens | Estoque (itens e categorias), empréstimos, devoluções, prazos, perdas e alertas de atraso (RF03 a RF11) |

As movimentações (empréstimos e devoluções) ficam no app `itens`, junto do estoque, porque cada uma altera a quantidade disponível de um item. O histórico de movimentações e de atividades (RF12) fica no app `usuarios` (modelo `Historico`) e é gravado pela função `registrar()` sempre que algo acontece no sistema.

Desenvolvido por Heitor Lisboa dos Santos, Gabriel Endrel da Silva, Pedro Jerônimo Mendonça da Silva e Kaiser Silva de Oliveira.

## Funcionalidades

| Código | Requisito | Status |
| ------ | ------------------------------------------------------------------------------------ | ------------------------------------- |
| RF01 | Cadastro de usuários (bolsista, coordenador de laboratório ou usuário autorizado) | Implementado (tela Autorizados) |
| RF02 | Autenticação de usuários por credenciais cadastradas | Implementado (login e logout) |
| RF03 | Cadastro de itens no estoque (nome, descrição, quantidade, categoria) | Implementado (tela Estoque) |
| RF04 | Atualização das informações de itens cadastrados | Implementado |
| RF05 | Remoção de itens do sistema | Implementado |
| RF06 | Consulta e busca de itens disponíveis no estoque | Implementado (busca por nome ou ID, filtro por categoria, CSV) |
| RF07 | Registro de empréstimos, com item, responsável e data de retirada | Implementado (tela Movimentações) |
| RF08 | Registro de devoluções, com data de devolução | Implementado (inclusive devolução parcial) |
| RF09 | Prazo limite de devolução para cada item emprestado | Implementado (5, 7, 10, 15 ou 30 dias) |
| RF10 | Alertas quando o prazo de devolução é ultrapassado | Implementado (sino de notificações) |
| RF11 | Registro de itens perdidos ou não devolvidos | Implementado (tela Perdas, com justificativa obrigatória) |
| RF12 | Histórico das movimentações e atividades dos usuários | Implementado (lista de Movimentações, Histórico no `/admin` e planilha do histórico por usuário ou de todos, por período, na tela Autorizados) |

## Regras de negócio

- Acesso ao sistema restrito a usuários moderadores (bolsistas, coordenadores de laboratório ou outros usuários autorizados).
- Todo usuário cadastrado precisa de matrícula e de e-mail institucional (`@escolar.ifrn.edu.br` ou `@academico.ifrn.edu.br`).
- Um item só pode ser emprestado se houver quantidade disponível em estoque.
- Todo item emprestado tem um prazo máximo de devolução, definido no momento do empréstimo.
- Todo item emprestado deve ser devolvido e registrado, exceto em casos de perda justificada.
- Itens não devolvidos no prazo podem ser registrados como perdidos após análise do moderador responsável.
- A quantidade em estoque é atualizada automaticamente a cada empréstimo, devolução, adição ou perda.
- Toda ação no sistema é registrada no histórico, com usuário responsável, data e tipo de operação.

## Tecnologias utilizadas

- Python
- Django
- HTML e CSS
- JavaScript
- SQLite (banco que acompanha o Django)
- python-dotenv

## Estrutura do projeto

```
ARCH/
├── venv/ # Ambiente virtual (não vai para o GitHub)
├── manage.py
├── .env # Variáveis de ambiente (não vai para o GitHub)
├── .env.example # Modelo do .env (vai para o GitHub)
├── .gitignore
├── requirements.txt
├── dados.json # Dump com dados fictícios de demonstração
├── setup/ # Configurações do projeto
│ ├── settings.py
│ ├── urls.py
│ ├── asgi.py
│ └── wsgi.py
├── itens/ # App do estoque, movimentações, perdas e alertas
│ ├── models.py
│ ├── views.py
│ ├── forms.py
│ ├── admin.py
│ ├── urls.py
│ └── migrations/
├── usuarios/ # App de usuários, permissões e histórico
│ ├── models.py
│ ├── views.py
│ ├── permissoes.py
│ ├── urls.py
│ └── migrations/
├── templates/ # Arquivos HTML
│ ├── base.html
│ ├── itens/
│ └── usuarios/
└── static/
└── css/
```

## Pré-requisitos

- Python instalado (versão 3.10 ou superior)
- Git instalado
- Conta no GitHub

## Como configurar o projeto na sua máquina

### 1. Clone o repositório

```
git clone https://github.com/Heitor-Lisboa/ARCH.git
cd ARCH
```

O comando `git clone` baixa uma cópia completa do projeto para a sua máquina.

### 2. Crie o ambiente virtual

O ambiente virtual isola as dependências do projeto do resto do sistema:

```
python -m venv ./venv
```

Ative o ambiente.

No Windows:

```
venv\Scripts\activate
```

No Linux ou Mac:

```
source venv/bin/activate
```

Quando ativar, o terminal passa a mostrar `(venv)` no início da linha.

### 3. Instale as dependências

Com a venv ativada, execute:

```
pip install -r requirements.txt
```

### 4. Crie o arquivo .env

Copie o arquivo modelo e renomeie para `.env`:

```
cp .env.example .env
```

No Windows, se o comando `cp` não funcionar:

```
copy .env.example .env
```

O `.env` deve conter algo como:

```
SECRET_KEY=
DEBUG=True
```

A `SECRET_KEY` fica vazia de propósito: cada pessoa gera a sua própria, e ela nunca é enviada para o GitHub.

### 5. Gere a sua SECRET_KEY

Com o ambiente ativado, execute:

```
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 6. Cole a chave no .env

Copie a chave impressa no terminal e cole no arquivo, sem aspas e sem espaços:

```
SECRET_KEY=<chave-gerada-no-passo-anterior>
DEBUG=True
```

### 7. Crie o banco de dados

O arquivo `db.sqlite3` também não vai para o GitHub. Cada máquina cria o seu banco local:

```
python manage.py migrate
```

### 8. Carregue os dados de demonstração (opcional)

O arquivo `dados.json`, na raiz do projeto, é um dump com categorias, itens, empréstimos (em dia, atrasado e devolvido), uma perda justificada e o histórico correspondente, para testar o sistema sem cadastrar tudo à mão. Com o banco já criado no passo 7:

```
python manage.py loaddata dados.json
```

> **Aviso:** todos os dados do `dados.json` (nomes de pessoas, matrículas, e-mails, itens e movimentações) são **fictícios**, criados apenas para teste e demonstração. Nenhum deles corresponde a pessoas reais.

O dump não contém senhas utilizáveis. Para entrar no sistema, crie o seu próprio acesso:

```
python manage.py createsuperuser
```

Para gerar um dump novo a partir do seu banco local:

```
python manage.py dumpdata auth.user usuarios itens --indent 2 --output dados.json
```

### 9. Rode o projeto

```
python manage.py runserver
```

Acesse `http://localhost:8000/` no navegador.


| Erro | Causa | Solução |
| --------------------------------------- | --------------------------------------------- | ------------------------------------------------------------ |
| `Defina SECRET_KEY no arquivo .env` | Arquivo `.env` não foi criado ou a `SECRET_KEY` está vazia | Refazer os passos 4 a 6 |
| Comando `manage.py` não é reconhecido | Ambiente virtual não está ativado | Verificar se o terminal mostra `(venv)` no início da linha |
| Página 404 no navegador | URL digitada não corresponde a nenhuma rota | Conferir os caminhos no `urls.py` de cada app |

## Próximos passos

- [x] Empréstimos, devoluções e prazos (RF07 a RF09)
- [x] Registro de perdas com justificativa (RF11)
- [x] Alertas de atraso (RF10) e histórico de movimentações (RF12)
- [x] Controle de permissões por tipo de usuário (Bolsista, Coordenador, Autorizado)
- [x] Relatórios de estoque, de empréstimos e de histórico em planilha (Excel)

## Equipe

- Heitor Lisboa dos Santos
- Gabriel Endrel da Silva
- Pedro Jerônimo Mendonça da Silva
- Kaiser Silva de Oliveira