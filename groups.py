from engine import norm

def select_group(title, config):
    if not config.get('enabled', True): return None
    for g in config.get('groups', []):
        if g.get('enabled', True) and norm(g['name'].strip()) == norm(title.strip()):
            return {**config, 'needs': g.get('needs') or config['needs'], 'group': g['name']}
    return None
