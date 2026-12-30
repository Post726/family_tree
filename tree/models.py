import calendar
import re
from django.core.exceptions import ValidationError
from django.db import models

def validate_partial_date(value):
    if not value:
        return
    if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", value):
        raise ValidationError('Use YYYY, YYYY-MM or YYYY-MM-DD.')
    parts = [int(p) for p in value.split('-')]
    if parts[0] < 1 or (len(parts) > 1 and not 1 <= parts[1] <= 12):
        raise ValidationError('Enter a valid date.')
    if len(parts) == 3 and not 1 <= parts[2] <= calendar.monthrange(parts[0], parts[1])[1]:
        raise ValidationError('Enter a valid date.')

class Person(models.Model):
    name = models.CharField(max_length=200)
    alternate_names = models.CharField(max_length=500, blank=True)
    biography = models.TextField(blank=True)
    birth_date = models.CharField(max_length=10, blank=True, validators=[validate_partial_date], help_text='Unknown, YYYY, YYYY-MM or YYYY-MM-DD')
    death_date = models.CharField(max_length=10, blank=True, validators=[validate_partial_date], help_text='Unknown, YYYY, YYYY-MM or YYYY-MM-DD')
    birth_location = models.CharField(max_length=300, blank=True)
    cause_of_death = models.TextField(blank=True)
    medical_history = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    class Meta:
        ordering = ['name', 'pk']
    def __str__(self):
        return self.name

class Parentage(models.Model):
    parent = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='children_links')
    child = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='parent_links')
    kind = models.CharField(max_length=20, choices=[('biological', 'Biological'), ('adoptive', 'Adoptive'), ('other', 'Other'), ('unknown', 'Unknown')], default='unknown')
    class Meta:
        constraints = [models.UniqueConstraint(fields=['parent', 'child'], name='unique_parent_child'), models.CheckConstraint(condition=~models.Q(parent=models.F('child')), name='different_parent_child')]
    def clean(self):
        super().clean()
        if not self.parent_id or not self.child_id: return
        if self.parent_id == self.child_id: raise ValidationError('A person cannot be their own parent.')
        seen, frontier = set(), [self.child_id]
        while frontier:
            current = frontier.pop()
            if current == self.parent_id: raise ValidationError('This relationship would create an ancestry cycle.')
            if current in seen: continue
            seen.add(current)
            frontier.extend(Parentage.objects.filter(parent_id=current).exclude(pk=self.pk).values_list('child_id', flat=True))
    def __str__(self): return f'{self.parent} ? {self.child} ({self.get_kind_display()})'

class Partnership(models.Model):
    person_a = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='partners_a')
    person_b = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='partners_b')
    class Meta:
        constraints = [models.UniqueConstraint(fields=['person_a', 'person_b'], name='unique_partnership'), models.CheckConstraint(condition=models.Q(person_a__lt=models.F('person_b')), name='ordered_partners')]
    def clean(self):
        super().clean()
        if not self.person_a_id or not self.person_b_id: return
        if self.person_a_id == self.person_b_id: raise ValidationError('A person cannot be their own partner.')
        if self.person_a_id > self.person_b_id: self.person_a_id, self.person_b_id = self.person_b_id, self.person_a_id
        if Partnership.objects.filter(person_a_id=self.person_a_id, person_b_id=self.person_b_id).exclude(pk=self.pk).exists(): raise ValidationError('This partnership already exists.')
    def __str__(self): return f'{self.person_a} & {self.person_b}'
