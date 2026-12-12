"""Pure Python reference reducer for the V2 wire contract, not production storage.
Caller must validate JSON schemas and authorize data before applying events.
No network, engine, API, model calls, or tenant ACL implemented here.
"""
from copy import deepcopy

class ResyncRequired(ValueError):
    pass

def require(condition, message):
    if not condition:
        raise ResyncRequired(message)

def check_scene(state):
    entities = state['entities']
    by_id = {e['entity_id']: e for e in entities}
    require(len(by_id) == len(entities), 'duplicate entity')
    for eid, entity in by_id.items():
        require(entity['asset_ref'] in state['assets'], 'unbound asset')
        parent = entity['parent_id']
        visited = {eid}
        while parent is not None:
            require(parent not in visited and parent in by_id, 'parent cycle or missing parent')
            visited.add(parent)
            parent = by_id[parent]['parent_id']

def apply_event(state, event):
    """Return a new snapshot; input is never mutated. Duplicate = same object.
    Scene graph validation is reference-only, not a substitute for QA/ACL.
    Rendered GPU state must advance separately after asynchronous asset loads.
    """
    require(event['schema_version'] == state['schema_version'] == 1, 'unsupported schema')
    require((event['world_id'], event['branch_id']) == (state['world_id'], state['branch_id']), 'wrong stream')
    n = event['sequence']
    if n <= state['event_watermark']:
        return state
    require(n == state['event_watermark'] + 1, 'gap')
    result = deepcopy(state)
    payload = event['payload']
    kind = event['type']
    if kind == 'revision.committed':
        require(payload['base_revision'] == state['revision_id'], 'stale base')
        require(payload['revision_id'] != state['revision_id'], 'revision must advance')
        require(payload['stable_revision_id'] == state['stable_revision_id'], 'stable pointer changes only via stable event')
        by_id = {e['entity_id']: e for e in result['entities']}
        for op in payload['operations']:
            if op['op'] == 'entity.upsert':
                by_id[op['entity']['entity_id']] = deepcopy(op['entity'])
            elif op['op'] == 'entity.remove':
                require(op['entity_id'] in by_id, 'unknown entity')
                del by_id[op['entity_id']]
            elif op['op'] == 'asset.bind':
                key, value = op['asset_ref'], op['asset']
                require(key not in result['assets'] or result['assets'][key] == value, 'immutable asset ref rebound')
                result['assets'][key] = deepcopy(value)
            elif op['op'] == 'environment.set':
                result['environment'] = deepcopy(op['environment'])
            else:
                raise ResyncRequired('unknown operation')
        result['entities'] = list(by_id.values())
        result['revision_id'] = payload['revision_id']
        result['playable'] = payload['playable']
        check_scene(result)
    elif kind == 'revision.stable':
        require(payload['revision_id'] == state['revision_id'] and state['playable'], 'stable must be validated playable work head')
        result['stable_revision_id'] = payload['revision_id']
    result['event_watermark'] = n
    return result

def replay(snapshot, events):
    check_scene(snapshot)
    for e in events:
        snapshot = apply_event(snapshot, e)
    return snapshot
