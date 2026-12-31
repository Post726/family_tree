from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Person, PersonAlias, Parentage, Partnership

class RegistrationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username',)
    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_active = False
        if commit: user.save()
        return user

class PersonForm(forms.ModelForm):
    aliases = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}), help_text='Enter one alternate name per line.')

    class Meta:
        model = Person
        fields = ('first_name', 'middle_name', 'last_name', 'maiden_name', 'aliases', 'biography', 'birth_date', 'death_date', 'life_status', 'birth_location', 'cause_of_death', 'medical_history', 'notes')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial['aliases'] = '\n'.join(self.instance.aliases.values_list('name', flat=True))

    def clean_aliases(self):
        aliases = [line.strip() for line in self.cleaned_data['aliases'].splitlines() if line.strip()]
        if any(len(name) > 200 for name in aliases):
            raise forms.ValidationError('Each alias must be 200 characters or fewer.')
        if len(set(aliases)) != len(aliases):
            raise forms.ValidationError('Each alias must be unique.')
        return aliases

    def save(self, commit=True):
        person = super().save(commit=commit)
        if commit:
            person.aliases.all().delete()
            PersonAlias.objects.bulk_create([PersonAlias(person=person, name=name) for name in self.cleaned_data['aliases']])
        return person

class ParentageForm(forms.ModelForm):
    class Meta:
        model = Parentage
        fields = '__all__'

class PartnershipForm(forms.ModelForm):
    class Meta:
        model = Partnership
        fields = '__all__'
