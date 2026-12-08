import csv
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify

from .forms import UsuarioForm
from .models import Historico, registrar
from .permissoes import exige, nome_do_tipo

User = get_user_model()


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    proximo = request.POST.get('next') or request.GET.get('next') or ''

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)

        if user is None:
            # UC02/E2: conta inativa tem mensagem própria
            conta = User.objects.filter(username__iexact=username).first()
            if conta and not conta.is_active and conta.check_password(password):
                erro = 'Esta conta está inativa. Procure um coordenador.'
            else:
                erro = 'Usuário ou senha inválidos.'
            return render(request, 'usuarios/login.html', {'erro': erro, 'proximo': proximo})

        login(request, user)
        if not request.POST.get('lembrar'):
            request.session.set_expiry(0)  # sessão termina ao fechar o navegador
        registrar(user, 'LOGIN', 'Entrou no sistema.')

        if proximo and url_has_allowed_host_and_scheme(
                proximo, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(proximo)
        return redirect('home')

    return render(request, 'usuarios/login.html', {'proximo': proximo})


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required(login_url='login')
def usuarios(request):
    lista = User.objects.select_related('perfil').order_by('first_name', 'username')
    linhas = [(u, nome_do_tipo(u)) for u in lista]
    return render(request, 'usuarios/usuarios.html', {'linhas': linhas})


@exige('gerenciar_usuarios')
def usuario_novo(request):
    form = UsuarioForm(request.POST or None, logado=request.user)
    if request.method == 'POST' and form.is_valid():
        user = form.salvar()
        registrar(request.user, 'CADASTRO', f'Usuário {user.username} cadastrado.')
        messages.success(request, f'Usuário {user.username} cadastrado.')
        return redirect('usuarios')
    return render(request, 'form.html', {
        'form': form, 'titulo': 'Cadastrar usuário', 'voltar': reverse('usuarios')})


@exige('gerenciar_usuarios')
def usuario_editar(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = UsuarioForm(request.POST or None, usuario=user, logado=request.user)
    if request.method == 'POST' and form.is_valid():
        user = form.salvar()
        registrar(request.user, 'ATUALIZACAO', f'Usuário {user.username} atualizado.')
        messages.success(request, f'Usuário {user.username} atualizado.')
        return redirect('usuarios')
    return render(request, 'form.html', {
        'form': form, 'titulo': f'Editar usuário: {user.username}', 'voltar': reverse('usuarios')})


@login_required
def perfil(request):
    """Qualquer usuário edita os próprios dados (o formulário trava tipo e conta ativa)."""
    eu = User.objects.get(pk=request.user.pk)
    form = UsuarioForm(request.POST or None, usuario=eu, logado=eu)
    if request.method == 'POST' and form.is_valid():
        user = form.salvar()
        if form.cleaned_data['senha']:
            update_session_auth_hash(request, user)  # trocar a senha não desloga o usuário
        registrar(request.user, 'ATUALIZACAO', f'Usuário {user.username} atualizou o próprio perfil.')
        messages.success(request, 'Seus dados foram atualizados.')
        return redirect('home')
    return render(request, 'form.html', {'form': form, 'titulo': 'Meu perfil', 'voltar': reverse('home')})


@exige('gerenciar_usuarios')
def usuario_excluir(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, 'Você não pode excluir a própria conta.')
        return redirect('usuarios')

    nome = f'usuário {user.username}'
    if request.method == 'POST':
        user.delete()
        registrar(request.user, 'REMOCAO', f'Removeu {nome}.')
        messages.success(request, f'Removido: {nome}.')
        return redirect('usuarios')
    return render(request, 'confirmar.html', {'nome': nome, 'voltar': reverse('usuarios')})


# Períodos do botão "Baixar logs" (valor do campo -> quantidade de dias). "todos" não tem limite.
PERIODOS = {'1': 1, '7': 7, '15': 15, '30': 30, '180': 180, '365': 365}


def _csv_historico(registros, arquivo, com_usuario):
    """Monta a planilha (CSV, abre no Excel) com as linhas do histórico."""
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{arquivo}"'
    response.write('\ufeff')  # BOM para o Excel abrir a acentuação corretamente

    writer = csv.writer(response, delimiter=';')
    cabecalho = ['Data/Hora', 'Ação', 'Descrição']
    if com_usuario:
        cabecalho.insert(1, 'Usuário')
    writer.writerow(cabecalho)

    for h in registros:
        linha = [timezone.localtime(h.data_hora).strftime('%d/%m/%Y %H:%M:%S'), h.get_acao_display(), h.descricao]
        if com_usuario:
            u = h.usuario
            nome = (f'{u.first_name} ({u.username})' if u.first_name else u.username) if u else '—'
            linha.insert(1, nome)
        writer.writerow(linha)
    return response


@exige('gerenciar_usuarios')
def usuario_historico_exportar(request, pk):
    """Histórico de um usuário, desde sempre (RF12)."""
    user = get_object_or_404(User, pk=pk)
    return _csv_historico(user.historico.all(), f'historico_{slugify(user.username) or user.pk}.csv', False)


@exige('gerenciar_usuarios')
def historico_exportar(request):
    """Histórico de todos os usuários, no período escolhido (1, 7, 15, 30 dias, 6 meses, 1 ano ou tudo)."""
    periodo = request.GET.get('periodo', 'todos')
    registros = Historico.objects.select_related('usuario')
    if periodo != 'todos':
        if periodo not in PERIODOS:
            messages.error(request, 'Período inválido.')
            return redirect('usuarios')
        registros = registros.filter(data_hora__gte=timezone.now() - timedelta(days=PERIODOS[periodo]))
    return _csv_historico(registros, f'historico_labmaker_{periodo}.csv', True)