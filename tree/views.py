from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods
from .forms import PersonForm, ParentageForm, PartnershipForm, RegistrationForm
from .models import Person, Parentage, Partnership

def register(request):
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return render(request, 'tree/registered.html')
    return render(request, 'tree/form.html', {'form': form, 'title': 'Request an account'})

@login_required
def people(request):
    query = request.GET.get('q', '').strip()[:200]
    order = request.GET.get('sort', 'name')
    if order not in ('name', '-name', 'birth_date', '-birth_date'): order = 'name'
    rows = Person.objects.filter(Q(name__icontains=query) | Q(alternate_names__icontains=query)).order_by(order, 'pk')
    return render(request, 'tree/people.html', {'people': rows, 'query': query})

@login_required
def person(request, pk):
    p = get_object_or_404(Person, pk=pk)
    partners = Partnership.objects.filter(Q(person_a=p) | Q(person_b=p)).select_related('person_a', 'person_b')
    return render(request, 'tree/person.html', {'person': p, 'parents': p.parent_links.select_related('parent'), 'children': p.children_links.select_related('child'), 'partners': partners})

@login_required
def edit_person(request, pk=None):
    obj = get_object_or_404(Person, pk=pk) if pk else None
    form = PersonForm(request.POST or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        return redirect('person', pk=obj.pk)
    return render(request, 'tree/form.html', {'form': form, 'title': 'Edit person' if obj else 'Add person'})

@login_required
@require_http_methods(['GET', 'POST'])
def delete_person(request, pk):
    obj = get_object_or_404(Person, pk=pk)
    if request.method == 'POST':
        obj.delete()
        return redirect('people')
    return render(request, 'tree/delete.html', {'person': obj})

@login_required
def relationships(request):
    return render(request, 'tree/relationships.html', {'parentages': Parentage.objects.select_related('parent', 'child'), 'partnerships': Partnership.objects.select_related('person_a', 'person_b')})

@login_required
def edit_relationship(request, kind, pk=None):
    model, form_class = (Parentage, ParentageForm) if kind == 'parentage' else (Partnership, PartnershipForm) if kind == 'partnership' else (None, None)
    if model is None:
        from django.http import Http404
        raise Http404
    obj = get_object_or_404(model, pk=pk) if pk else None
    form = form_class(request.POST or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('relationships')
    return render(request, 'tree/form.html', {'form': form, 'title': 'Edit relationship' if obj else 'Add relationship'})

@login_required
@require_http_methods(['GET', 'POST'])
def delete_relationship(request, kind, pk):
    from django.http import Http404
    model = {'parentage': Parentage, 'partnership': Partnership}.get(kind)
    if not model: raise Http404
    obj = get_object_or_404(model, pk=pk)
    if request.method == 'POST':
        obj.delete()
        return redirect('relationships')
    return render(request, 'tree/delete_relationship.html', {'relationship': obj})
