"""Recreate the original experiment's live-section selectors from its baseline."""
import re


def selected(groups, model, preferred, parent_order):
    by_provider = {group['provider'].split('/')[-1]:group for group in groups}
    expanded = []
    lookup = {}
    seen = set()
    for section in getattr(model,'layout_sections',model.sections):
        if section['name'] == '.text.Os3kEntry':
            continue
        key = section['provider'].split('/')[-1],section['name']
        if key in seen:
            continue
        seen.add(key)
        if not re.fullmatch(r'[.\w$-]+',section['name']):
            raise ValueError('unsupported input section selector: '+section['name'])
        owner = by_provider[key[0]]
        group = dict(owner,id='s'+str(len(expanded)),input_section=section['name'],parent=owner['id'])
        expanded.append(group)
        lookup[key] = group['id']
    order = []
    for index in preferred:
        section = model.sections[index]
        key = section['provider'].split('/')[-1],section['name']
        if key in lookup and lookup[key] not in order:
            order.append(lookup[key])
    by_id = {group['id']:group for group in groups}
    expanded.extend(by_id[key] for key in parent_order if key in by_id)
    present = {group['id'] for group in expanded}
    expanded.extend(group for group in groups if group['id'] not in present)
    children = {}
    for group in expanded:
        if 'parent' in group:
            children.setdefault(group['parent'],[]).append(group['id'])
    edges = {key for ids in children.values() for key in (ids[0],ids[-1])}
    return expanded,order,edges


def boundaries(edges):
    def filter_boundaries(candidates):
        kept = []
        for boundary in candidates:
            if boundary['group'] in edges or not kept or boundary['address']-kept[-1]['address'] >= 1024:
                kept.append(boundary)
        return kept
    return filter_boundaries
