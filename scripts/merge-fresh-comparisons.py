#!/usr/bin/env python3
"""
Merge fresh YC W26 comparison responses (skill-enhanced + vanilla) into comparison files.
Reads agent JSONL outputs, matches by prompt text, and creates comparison JSONs.
"""
import json, os, glob

AGENTS_DIR = "/Users/txu/.claude/projects/-Users-txu-Projects-founder-cli/b2033e97-4c14-4715-a4b9-576c6f4bb3dd/subagents"
COMP_DIR = "/Users/txu/Projects/founder-cli/docs/comparisons"
FRESH_FILE = "/Users/txu/Projects/founder-cli/docs/examples-fresh.json"

# Load fresh questions
with open(FRESH_FILE) as f:
    fresh_qs = {q['id']: q for q in json.load(f)}

# Build prompt -> id lookup (first 60 chars of prompt)
prompt_to_id = {}
for qid, q in fresh_qs.items():
    key = q['prompt'][:60].strip()
    prompt_to_id[key] = qid

# Extract all agent responses
agent_responses = {}  # {agent_id: {prompt, response, is_skill}}
for jsonl_path in sorted(glob.glob(os.path.join(AGENTS_DIR, "agent-*.jsonl"))):
    agent_id = os.path.basename(jsonl_path).replace('agent-', '').replace('.jsonl', '')
    try:
        prompt_text = None
        response_text = None
        is_skill = False
        with open(jsonl_path) as f:
            for line in f:
                msg = json.loads(line)
                if msg.get('type') == 'user':
                    content = msg.get('message', {}).get('content', '')
                    if isinstance(content, list):
                        content = ' '.join(b.get('text', '') for b in content if isinstance(b, dict))
                    # Check if skill-enhanced
                    if 'world-class business strategist' in content or '530+ frameworks' in content:
                        is_skill = True
                    # Extract the question
                    start = content.find('Question: "')
                    if start != -1:
                        start += len('Question: "')
                        end = content.find('"', start + 20)
                        if end != -1:
                            prompt_text = content[start:end]
                    elif '"' in content:
                        s = content.find('"')
                        e = content.rfind('"')
                        if s != e:
                            prompt_text = content[s+1:e]
                elif msg.get('type') == 'assistant':
                    content = msg.get('message', {}).get('content', [])
                    if isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get('type') == 'text':
                                response_text = block['text']
                    elif isinstance(content, str):
                        response_text = content
        if prompt_text and response_text:
            agent_responses[agent_id] = {
                'prompt': prompt_text,
                'response': response_text,
                'is_skill': is_skill
            }
    except Exception as e:
        pass

# Match agents to fresh questions
matched = {}  # {qid: {skill: response, vanilla: response}}
for agent_id, data in agent_responses.items():
    key = data['prompt'][:60].strip()
    qid = prompt_to_id.get(key)
    if not qid:
        # Fuzzy match
        for k, v in prompt_to_id.items():
            if k[:40] in data['prompt'][:50] or data['prompt'][:40] in k[:50]:
                qid = v
                break
    if not qid:
        continue
    if qid not in matched:
        matched[qid] = {}
    if data['is_skill']:
        matched[qid]['skill'] = data['response']
    else:
        matched[qid]['vanilla'] = data['response']

# Create comparison files
created = 0
for qid, responses in sorted(matched.items()):
    if qid not in fresh_qs:
        continue
    q = fresh_qs[qid]
    comp = {
        'id': q['id'],
        'title': q['title'],
        'slug': q['slug'],
        'category': q['category'],
        'tags': q['tags'],
        'prompt': q['prompt'],
        'context': q['context'],
        'founderCliResponse': responses.get('skill', ''),
        'founderCliMeta': {
            'model': 'Claude Opus 4.6 (Skill-Enhanced)',
            'frameworks': 3,
            'generatedAt': '2026-03-24T00:00:00Z'
        },
        'genericResponses': {}
    }
    if 'vanilla' in responses:
        comp['genericResponses']['claude'] = {
            'model': 'Claude Opus 4.6',
            'modelId': 'claude-opus-4-6',
            'response': responses['vanilla'],
            'tokensOut': len(responses['vanilla'].split()),
            'generatedAt': '2026-03-24T00:00:00Z'
        }

    out_path = os.path.join(COMP_DIR, f"{str(qid).zfill(3)}-{q['slug']}.json")
    with open(out_path, 'w') as f:
        json.dump(comp, f, indent=2)
    created += 1
    has_skill = 'skill' in responses
    has_vanilla = 'vanilla' in responses
    print(f"  + {qid}. {q['title']} (skill={has_skill}, vanilla={has_vanilla}, skill_len={len(responses.get('skill',''))}, vanilla_len={len(responses.get('vanilla',''))})")

print(f"\nCreated {created} fresh comparison files. Matched {len(matched)} questions.")
