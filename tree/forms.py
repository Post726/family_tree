from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Person, Parentage, Partnership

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
    class Meta:
        model = Person
        fields = '__all__'

class ParentageForm(forms.ModelForm):
    class Meta:
        model = Parentage
        fields = '__all__'

class PartnershipForm(forms.ModelForm):
    class Meta:
        model = Partnership
        fields = '__all__'
