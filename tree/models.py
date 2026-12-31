import calendar
import re
import uuid
import logging
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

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
    first_name = models.CharField(max_length=100, blank=True)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    maiden_name = models.CharField(max_length=100, blank=True)
    biography = models.TextField(blank=True)
    birth_date = models.CharField(max_length=10, blank=True, validators=[validate_partial_date], help_text='Unknown, YYYY, YYYY-MM or YYYY-MM-DD')
    death_date = models.CharField(max_length=10, blank=True, validators=[validate_partial_date], help_text='Unknown, YYYY, YYYY-MM or YYYY-MM-DD')
    life_status = models.CharField(max_length=12, choices=[('unknown', 'Unknown'), ('living', 'Living'), ('deceased', 'Deceased')], default='unknown')
    birth_location = models.CharField(max_length=300, blank=True)
    cause_of_death = models.TextField(blank=True)
    medical_history = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    class Meta:
        ordering = ['first_name', 'middle_name', 'last_name', 'pk']
    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return ' '.join(part.strip() for part in (self.first_name, self.middle_name, self.last_name) if part.strip())

    def clean(self):
        super().clean()
        if not any(part.strip() for part in (self.first_name, self.middle_name, self.last_name)):
            raise ValidationError('Enter at least one name.')
        if self.life_status == 'living' and self.death_date:
            raise ValidationError({'life_status': 'A person with a death date cannot be marked as living.'})

class PersonAlias(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='aliases')
    name = models.CharField(max_length=200)

    class Meta:
        ordering = ['name', 'pk']
        constraints = [models.UniqueConstraint(fields=['person', 'name'], name='unique_person_alias')]

    def __str__(self):
        return self.name

class PersonPhoto(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='photos')
    key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    extension = models.CharField(max_length=4, choices=[('jpg', 'JPEG'), ('png', 'PNG')])
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    crop_x = models.DecimalField(max_digits=4, decimal_places=3, default=Decimal('0.500'), validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('1'))])
    crop_y = models.DecimalField(max_digits=4, decimal_places=3, default=Decimal('0.500'), validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('1'))])
    crop_zoom = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal('1.00'), validators=[MinValueValidator(Decimal('1')), MaxValueValidator(Decimal('4'))])

    class Meta:
        ordering = ['-is_primary', 'created_at', 'pk']
        constraints = [models.UniqueConstraint(fields=['person'], condition=models.Q(is_primary=True), name='one_primary_photo_per_person')]


@receiver(post_delete, sender=PersonPhoto)
def remove_photo_files_after_commit(sender, instance, using, **kwargs):
    from .photos import delete_photo_files
    key, extension = instance.key, instance.extension
    def remove_files():
        try:
            delete_photo_files(key, extension)
        except (OSError, ValueError):
            logging.getLogger(__name__).warning('Could not remove a deleted photo file; check private photo storage.')
    transaction.on_commit(remove_files, using=using)

class UserPersonLink(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tree_link')
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='linked_users')

    def __str__(self):
        return f'{self.user} — {self.person}'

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
    status = models.CharField(max_length=12, choices=[('unknown', 'Unknown'), ('partnered', 'Partnered'), ('married', 'Married'), ('divorced', 'Divorced')], default='unknown')
    class Meta:
        constraints = [models.UniqueConstraint(fields=['person_a', 'person_b'], name='unique_partnership'), models.CheckConstraint(condition=models.Q(person_a__lt=models.F('person_b')), name='ordered_partners')]
    def clean(self):
        super().clean()
        if not self.person_a_id or not self.person_b_id: return
        if self.person_a_id == self.person_b_id: raise ValidationError('A person cannot be their own partner.')
        if self.person_a_id > self.person_b_id: self.person_a_id, self.person_b_id = self.person_b_id, self.person_a_id
        if Partnership.objects.filter(person_a_id=self.person_a_id, person_b_id=self.person_b_id).exclude(pk=self.pk).exists(): raise ValidationError('This partnership already exists.')
    def __str__(self): return f'{self.person_a} & {self.person_b} ({self.get_status_display()})'
