from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone


class Categoria(models.Model):
    nome = models.CharField(max_length=50, unique=True)
    descricao = models.TextField(blank=True, null=True)
    criada_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nome


class Item(models.Model):
    STATUS = [
        ('ESTOQUE', 'Em Estoque'),
        ('BAIXO', 'Baixo Estoque'),
        ('REPARO', 'Necessita de Reparo'),
        ('ESGOTADO', 'Esgotado'),
    ]

    codigo = models.CharField(max_length=30, unique=True, blank=True, help_text='Deixe em branco para gerar automaticamente.')
    nome = models.CharField(max_length=100)
    descricao = models.TextField(blank=True, null=True)

    quantidade_total = models.IntegerField(default=1)
    # Calculado: total - o que está emprestado (saídas - entradas)
    quantidade_disponivel = models.IntegerField(default=1, editable=False)

    status = models.CharField(max_length=10, choices=STATUS, default='ESTOQUE')
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="itens")
    criado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nome} ({self.codigo})"

    def _soma(self, tipo, ignorar=None):
        movs = self.movimentacoes.filter(tipo=tipo)
        if ignorar:
            movs = movs.exclude(pk=ignorar)
        return movs.aggregate(s=Sum('quantidade'))['s'] or 0

    def _perdido_em_emprestimos(self):
        """Unidades perdidas que estavam emprestadas (já não voltarão, então deixam de contar como emprestadas)."""
        return self.perdas.filter(emprestimo__isnull=False).aggregate(s=Sum('quantidade'))['s'] or 0

    @property
    def emprestado(self):
        """Unidades que saíram e ainda não voltaram nem foram dadas como perdidas."""
        if not self.pk:
            return 0
        return self._soma('S') - self._soma('E') - self._perdido_em_emprestimos()

    def disponivel_sem(self, mov_pk=None):
        """Quanto estaria livre se a saída `mov_pk` não existisse (usado ao editar um empréstimo)."""
        return self.quantidade_total - (self._soma('S', mov_pk) - self._soma('E') - self._perdido_em_emprestimos())

    def save(self, *args, **kwargs):
        self.quantidade_disponivel = max(self.quantidade_total - self.emprestado, 0)

        if self.quantidade_disponivel == 0:
            self.status = 'ESGOTADO'
        elif self.status == 'ESGOTADO':
            self.status = 'ESTOQUE'
        super().save(*args, **kwargs)

        if not self.codigo:  # código automático: ITM-0001, ITM-0002...
            self.codigo = f'ITM-{self.pk:04d}'
            super().save(update_fields=['codigo'])


class Movimentacao(models.Model):
    ENTRADA = 'E'
    SAIDA = 'S'
    TIPO_CHOICES = [(ENTRADA, 'Entrada'), (SAIDA, 'Saída')]
    PRAZO_CHOICES = [(5, '5 dias'), (7, '7 dias'), (10, '10 dias'), (15, '15 dias'), (30, '30 dias')]

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name='movimentacoes')
    quantidade = models.PositiveIntegerField()
    tipo = models.CharField(max_length=1, choices=TIPO_CHOICES)

    # Saída (empréstimo)
    emprestado_a = models.CharField(max_length=100, blank=True, help_text='Obrigatório em saídas.')
    prazo_dias = models.PositiveIntegerField(
        choices=PRAZO_CHOICES, null=True, blank=True,
        help_text='Obrigatório em saídas. A devolução prevista é calculada a partir do dia do empréstimo.'
    )
    data_prevista = models.DateField(null=True, blank=True, editable=False)

    # Entrada (devolução): qual empréstimo está sendo devolvido
    emprestimo = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.PROTECT,
        related_name='devolucoes', limit_choices_to={'tipo': 'S'},
        verbose_name='empréstimo devolvido',
        help_text='Obrigatório em entradas.'
    )

    data_hora = models.DateTimeField(auto_now_add=True)
    # Moderador responsável pelo registro (RF07 e RN07). Preenchido pela view, não pelo formulário.
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+', editable=False, verbose_name='registrado por'
    )

    class Meta:
        ordering = ['-data_hora']

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.item.nome} ({self.quantidade})"

    @property
    def perdido(self):
        return self.perdas.aggregate(s=Sum('quantidade'))['s'] or 0

    @property
    def pendente(self):
        if self.tipo != self.SAIDA:
            return 0
        devolvido = self.devolucoes.aggregate(s=Sum('quantidade'))['s'] or 0
        return max(self.quantidade - devolvido - self.perdido, 0)

    @property
    def dias_atraso(self):
        if self.data_prevista and self.pendente > 0:
            return max((timezone.localdate() - self.data_prevista).days, 0)
        return 0

    @property
    def situacao(self):
        if self.tipo != self.SAIDA:
            return ''
        if self.pendente == 0:
            return 'Perdido' if self.perdido else 'Devolvido'
        return 'Atrasado' if self.dias_atraso > 0 else 'Em dia'

    @property
    def pessoa(self):
        return self.emprestado_a or (self.emprestimo.emprestado_a if self.emprestimo_id else '')

    def clean(self):
        if not self.item_id or self.quantidade is None:
            return

        if self.tipo == self.SAIDA:
            if not self.emprestado_a:
                raise ValidationError({'emprestado_a': 'Informe quem está levando o item.'})
            if not self.prazo_dias:
                raise ValidationError({'prazo_dias': 'Escolha o prazo de devolução.'})

            livre = self.item.disponivel_sem(self.pk)
            if self.quantidade > livre:
                raise ValidationError({'quantidade': f'Só há {max(livre, 0)} unidade(s) disponível(is).'})

            if self.pk:
                baixado = (self.devolucoes.aggregate(s=Sum('quantidade'))['s'] or 0) + self.perdido
                if self.quantidade < baixado:
                    raise ValidationError({'quantidade': f'{baixado} unidade(s) deste empréstimo já foram devolvidas ou perdidas.'})

        elif self.tipo == self.ENTRADA:
            if not self.emprestimo_id:
                raise ValidationError({'emprestimo': 'Escolha o empréstimo que está sendo devolvido.'})
            if self.emprestimo.item_id != self.item_id:
                raise ValidationError({'emprestimo': 'Esse empréstimo é de outro item.'})

            ja_devolvido = self.emprestimo.devolucoes.exclude(pk=self.pk).aggregate(s=Sum('quantidade'))['s'] or 0
            falta = self.emprestimo.quantidade - ja_devolvido - self.emprestimo.perdido
            if self.quantidade > falta:
                raise ValidationError({'quantidade': f'Só faltam {falta} unidade(s) para devolver neste empréstimo.'})

    def save(self, *args, **kwargs):
        if self.tipo == self.SAIDA and self.prazo_dias:
            base = timezone.localtime(self.data_hora).date() if self.data_hora else timezone.localdate()
            self.data_prevista = base + timedelta(days=self.prazo_dias)
        else:
            self.data_prevista = None
        super().save(*args, **kwargs)


class Perda(models.Model):
    """Item perdido ou não devolvido (RF11). Reduz a quantidade total do item."""
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name='perdas')
    emprestimo = models.ForeignKey(
        Movimentacao, null=True, blank=True, on_delete=models.PROTECT, related_name='perdas',
        limit_choices_to={'tipo': 'S'}, verbose_name='empréstimo',
        help_text='Deixe em branco se o item estava no estoque (não emprestado).'
    )
    quantidade = models.PositiveIntegerField()
    justificativa = models.TextField()
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    data_hora = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-data_hora']

    def __str__(self):
        return f'Perda: {self.item.nome} ({self.quantidade})'

    @property
    def pessoa(self):
        return self.emprestimo.emprestado_a if self.emprestimo_id else ''

    def clean(self):
        if self.quantidade is None:
            return
        if self.emprestimo_id:
            pendente = self.emprestimo.pendente
            if self.quantidade > pendente:
                raise ValidationError({'quantidade': f'Só restam {pendente} unidade(s) a devolver neste empréstimo.'})
        elif self.item_id:
            livre = self.item.quantidade_disponivel
            if self.quantidade > livre:
                raise ValidationError({'quantidade': f'Só há {livre} unidade(s) disponível(is) em estoque.'})


# Qualquer criação, edição ou exclusão de movimentação recalcula o estoque do item.
@receiver([post_save, post_delete], sender=Movimentacao)
def recalcular_estoque(sender, instance, raw=False, **kwargs):
    if raw:  # carregando um dump (loaddata): o banco ainda está incompleto e o estoque já vem calculado no arquivo
        return
    Item.objects.get(pk=instance.item_id).save()