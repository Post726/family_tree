from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Value, Prefetch
from django.db.models.functions import Concat, Replace, Trim
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from .forms import PersonForm, PhotoCropForm, PhotoUploadForm, ParentageForm, PartnershipForm, RegistrationForm
from .models import Person, PersonPhoto, Parentage, Partnership, UserPersonLink
from .photos import delete_photo_files, ensure_thumbnail, photo_path, prepare_photo, write_photo_files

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
    named = Person.objects.annotate(sort_name=Trim(Replace(Concat('first_name', Value(' '), 'middle_name', Value(' '), 'last_name'), Value('  '), Value(' '))))
    rows = named.filter(Q(sort_name__icontains=query) | Q(first_name__icontains=query) | Q(middle_name__icontains=query) | Q(last_name__icontains=query) | Q(maiden_name__icontains=query) | Q(aliases__name__icontains=query)).distinct().order_by({'name': 'sort_name', '-name': '-sort_name'}.get(order, order), 'pk')
    return render(request, 'tree/people.html', {'people': rows, 'query': query})

@login_required
def person(request, pk):
    p = get_object_or_404(Person, pk=pk)
    partners = Partnership.objects.filter(Q(person_a=p) | Q(person_b=p)).select_related('person_a', 'person_b')
    return render(request, 'tree/person.html', {'person': p, 'parents': p.parent_links.select_related('parent'), 'children': p.children_links.select_related('child'), 'partners': partners, 'photos': p.photos.all(), 'photo_form': PhotoUploadForm()})

@login_required
@require_http_methods(['POST'])
def upload_photo(request, pk):
    owner = get_object_or_404(Person, pk=pk)
    form = PhotoUploadForm(request.POST, request.FILES)
    if getattr(request, 'photo_upload_too_large', False):
        return HttpResponse('The photo must be no larger than 5 MB.', status=413, content_type='text/plain')
    if form.is_valid():
        try:
            extension, full = prepare_photo(form.cleaned_data['image'])
        except ValidationError as exc:
            form.add_error('image', exc)
        else:
            photo = PersonPhoto(person=owner, extension=extension)
            written = False
            try:
                with transaction.atomic():
                    photo.is_primary = not owner.photos.filter(is_primary=True).exists()
                    write_photo_files(photo.key, extension, full)
                    written = True
                    photo.save()
            except BaseException:
                if written:
                    delete_photo_files(photo.key, extension)
                raise
            return redirect('photo_crop', key=photo.key)
    partners = Partnership.objects.filter(Q(person_a=owner) | Q(person_b=owner)).select_related('person_a', 'person_b')
    return render(request, 'tree/person.html', {'person': owner, 'parents': owner.parent_links.select_related('parent'), 'children': owner.children_links.select_related('child'), 'partners': partners, 'photos': owner.photos.all(), 'photo_form': form}, status=400)

@login_required
@require_http_methods(['GET'])
def photo_file(request, key, thumbnail=False):
    photo = get_object_or_404(PersonPhoto, key=key)
    try:
        image_file = (ensure_thumbnail(photo) if thumbnail else photo_path(photo.key, photo.extension)).open('rb')
    except (OSError, ValueError):
        raise Http404
    response = FileResponse(image_file, content_type='image/png' if thumbnail or photo.extension == 'png' else 'image/jpeg')
    response['Content-Disposition'] = f'inline; filename="photo.{"png" if thumbnail else photo.extension}"'
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response

@login_required
@require_http_methods(['GET', 'POST'])
def crop_photo(request, key):
    photo = get_object_or_404(PersonPhoto.objects.select_related('person'), key=key)
    form = PhotoCropForm(request.POST or None, instance=photo)
    if request.method == 'POST' and form.is_valid():
        PersonPhoto.objects.filter(pk=photo.pk).update(**{field: form.cleaned_data[field] for field in ('crop_x', 'crop_y', 'crop_zoom')})
        return redirect('person', pk=photo.person_id)
    return render(request, 'tree/crop_photo.html', {'photo': photo, 'form': form})

@login_required
@require_http_methods(['POST'])
def primary_photo(request, key):
    photo = get_object_or_404(PersonPhoto, key=key)
    with transaction.atomic():
        PersonPhoto.objects.filter(person=photo.person, is_primary=True).exclude(pk=photo.pk).update(is_primary=False)
        PersonPhoto.objects.filter(pk=photo.pk).update(is_primary=True)
    return redirect('person', pk=photo.person_id)

@login_required
@require_http_methods(['GET', 'POST'])
def delete_photo(request, key):
    photo = get_object_or_404(PersonPhoto.objects.select_related('person'), key=key)
    if request.method == 'POST':
        person_id, was_primary = photo.person_id, photo.is_primary
        with transaction.atomic():
            photo.delete()
            if was_primary:
                next_photo = PersonPhoto.objects.filter(person_id=person_id).order_by('created_at', 'pk').first()
                if next_photo:
                    PersonPhoto.objects.filter(pk=next_photo.pk).update(is_primary=True)
        return redirect('person', pk=person_id)
    return render(request, 'tree/delete_photo.html', {'photo': photo})

def family_scope(focal_id, parentages, partnerships, ancestors=True, descendants=True):
    """Return selected blood/other parentage relatives and their immediate partners."""
    included = {focal_id}
    parents_by_child, children_by_parent = {}, {}
    for link in parentages:
        parents_by_child.setdefault(link.child_id, []).append(link.parent_id)
        children_by_parent.setdefault(link.parent_id, []).append(link.child_id)
    for enabled, reverse_direction in ((ancestors, True), (descendants, False)):
        if not enabled:
            continue
        seen, queue = {focal_id}, [focal_id]
        while queue:
            current = queue.pop()
            connections = parents_by_child if reverse_direction else children_by_parent
            for end in connections.get(current, []):
                if end not in seen:
                    seen.add(end)
                    queue.append(end)
        included.update(seen)
    relatives = set(included)
    for link in partnerships:
        if link.person_a_id in relatives or link.person_b_id in relatives:
            included.update((link.person_a_id, link.person_b_id))
    return included

def tree_context(request):
    people = list(Person.objects.prefetch_related(Prefetch('photos', queryset=PersonPhoto.objects.filter(is_primary=True), to_attr='primary_photos')))
    people.sort(key=lambda person: (person.display_name.casefold(), person.pk))
    parentages = list(Parentage.objects.all())
    partnerships = list(Partnership.objects.all())
    association = UserPersonLink.objects.filter(user=request.user).first()
    by_id = {str(p.pk): p for p in people}
    if request.GET.get('scope') == 'all':
        selected = []
    elif 'focus' in request.GET:
        selected = list(dict.fromkeys(request.GET.getlist('focus')))
    elif request.GET.get('person'):
        selected = [request.GET['person']]
    else:
        selected = [str(association.person_id)] if association else []
    if any(identifier not in by_id for identifier in selected):
        raise Http404
    foci = [by_id[identifier] for identifier in selected]
    show_all = not foci
    filtered = request.GET.get('filter') == '1'
    ancestors = request.GET.get('ancestors') == '1' if filtered else True
    descendants = request.GET.get('descendants') == '1' if filtered else True
    included = {p.pk for p in people} if show_all else set().union(*(family_scope(p.pk, parentages, partnerships, ancestors, descendants) for p in foci))
    visible = [p for p in people if p.pk in included]
    edges = [{'parent': r.parent_id, 'child': r.child_id, 'kind': r.get_kind_display()} for r in parentages if r.parent_id in included and r.child_id in included]
    partners = [{'a': r.person_a_id, 'b': r.person_b_id, 'status': r.get_status_display()} for r in partnerships if r.person_a_id in included and r.person_b_id in included]
    data = {'foci': [p.pk for p in foci], 'ancestors': ancestors, 'descendants': descendants, 'show_all': show_all, 'omitted': len(people) - len(visible), 'people': [{'id': p.pk, 'name': p.display_name, 'birth': p.birth_date, 'death': p.death_date, 'life_status': p.get_life_status_display(), 'birth_location': p.birth_location, 'thumbnail': reverse('photo_thumbnail', args=[p.primary_photos[0].key]) if p.primary_photos else '', 'url': reverse('person', args=[p.pk])} for p in visible], 'parentages': edges, 'partnerships': partners}
    return {'people': people, 'visible': visible, 'data': data, 'foci': foci, 'association': association}

@login_required
def family_tree(request):
    return render(request, 'tree/tree.html', tree_context(request))

@login_required
def family_tree_data(request):
    response = JsonResponse(tree_context(request)['data'])
    response['Cache-Control'] = 'no-store'
    return response

@login_required
@require_http_methods(['GET', 'POST'])
def link_person(request):
    people = sorted(Person.objects.all(), key=lambda p: (p.display_name.casefold(), p.pk))
    association = UserPersonLink.objects.filter(user=request.user).first()
    if request.method == 'POST':
        chosen = request.POST.get('person', '')
        if not chosen:
            UserPersonLink.objects.filter(user=request.user).delete()
        else:
            person = next((p for p in people if str(p.pk) == chosen), None)
            if not person:
                raise Http404
            UserPersonLink.objects.update_or_create(user=request.user, defaults={'person': person})
        return redirect('tree')
    return render(request, 'tree/link_person.html', {'people': people, 'association': association})

@login_required
def edit_person(request, pk=None):
    obj = get_object_or_404(Person, pk=pk) if pk else None
    form = PersonForm(request.POST or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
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
