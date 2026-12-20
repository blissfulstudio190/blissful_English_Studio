"""Shared Responses API output extraction; product adapters own validation."""
def response_text(result, *, messages_only=True, require_output=False, missing_text_empty=False):
    items = result['output'] if require_output else result.get('output', [])
    return ''.join(
        part.get('text', '') if missing_text_empty else part['text']
        for item in items if not messages_only or item.get('type') == 'message'
        for part in item.get('content', []) if part.get('type') == 'output_text'
    )
