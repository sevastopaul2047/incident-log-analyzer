"""Synchronous OpenRouter boundary. Routes run this in a worker thread."""
import os
import re
from decimal import Decimal, InvalidOperation
from threading import Lock
from time import monotonic

import httpx

from .diagnosis import template, validate
from .evidence import encode, estimate, select

BASE = 'https://openrouter.ai/api/v1'
_cache = {}
_lock = Lock()

MESSAGES = {
    'incomplete_response': 'Generation stopped before completion. Try a different verified free model or adjust the output limit.',
    'invalid_response': 'The response failed format or evidence validation.',
    'authentication_failed': 'Check OpenRouter credentials and access.',
    'missing_credentials': 'Configure OPENROUTER_API_KEY to enable diagnosis.',
    'rate_limited': 'OpenRouter rate limit reached. Try again later.',
    'insufficient_context': 'The available context cannot fit the evidence and instructions.',
    'unsupported_model': 'The model lacks required limits or output controls.',
    'free_model_required': 'Use openrouter/free or a verified zero-price :free model.',
    'model_unavailable': 'The requested model or parameter combination is unavailable.',
    'empty_evidence': 'No events to diagnose.',
    'invalid_budget': 'Check the configured token budgets.',
}


class Unavailable(Exception):
    pass


def request(client, method, path, **kwargs):
    for attempt in range(2):
        try:
            response = client.request(method, BASE + path, **kwargs)
        except httpx.TimeoutException:
            raise Unavailable('timeout')
        except httpx.RequestError:
            raise Unavailable('network_error')
        if method == 'GET' and response.status_code in (502, 503, 504) and attempt == 0:
            continue
        if response.status_code in (401, 403):
            raise Unavailable('authentication_failed')
        if response.status_code == 429:
            raise Unavailable('rate_limited')
        if not response.is_success:
            raise Unavailable('model_unavailable' if response.status_code in (400, 404)
                              else 'provider_unavailable')
        data = response.json()
        if not isinstance(data, dict) or 'error' in data:
            raise Unavailable('provider_unavailable')
        return data


def capabilities(client, model):
    if model != 'openrouter/free' and not re.fullmatch(r'~?[\w.-]+/[\w.-]+:free', model):
        raise Unavailable('free_model_required')
    with _lock:
        if monotonic() >= _cache.get('expires', 0):
            catalog = request(client, 'GET', '/models', timeout=8)
            models = {m['id']: m for m in catalog['data']}
            _cache.update(expires=monotonic() + 300, models=models)
        info = _cache['models'].get(model)
    if not info:
        raise Unavailable('model_unavailable')
    pricing = info.get('pricing') or {}
    try:
        if not {'prompt', 'completion'} <= pricing.keys() or any(
                Decimal(str(price)) != 0 for price in pricing.values()):
            raise Unavailable('free_model_required')
    except InvalidOperation:
        raise Unavailable('free_model_required')
    params = set(info.get('supported_parameters') or [])
    top = info.get('top_provider') or {}
    limits = [n for n in (info.get('context_length'), top.get('context_length')) if n is not None]
    maximum = top.get('max_completion_tokens')
    if (not limits or any(type(n) != int or n <= 0 for n in limits)
            or maximum is not None and (type(maximum) != int or maximum <= 0)
            or not params.intersection({'max_tokens', 'max_completion_tokens'})):
        raise Unavailable('unsupported_model')
    return params, min(limits), maximum


def setting(key, default):
    try:
        n = int(os.getenv(key, str(default)))
    except ValueError:
        raise Unavailable('invalid_budget')
    if not 1 <= n <= 64000:
        raise Unavailable('invalid_budget')
    return n


def prepare(report, model, capabilities):
    params, context, maximum = capabilities
    output = min(setting('DIAGNOSIS_OUTPUT_TOKENS', 2000), maximum or context, context // 3)
    limit = min(setting('DIAGNOSIS_INPUT_TOKENS', 8000), context - output - max(256, context // 10))
    body = template(model, params, output)
    budget = min(setting('DIAGNOSIS_EVIDENCE_TOKENS', 6000), limit - estimate(body) - 64)
    for _ in range(3):
        try:
            package, meta = select(report, budget)
        except ValueError:
            break
        body['messages'][1]['content'] = encode(package)
        tokens = estimate(body) + 64
        if tokens <= limit:
            meta.update(estimated_input_tokens=tokens, input_limit=limit, output_limit=output,
                        context_window=context, format=body.get('response_format', {}).get('type', 'prompt'))
            return body, meta
        budget -= tokens - limit + 32
    raise Unavailable('insufficient_context')


def diagnose(report, transport=None):
    key = os.getenv('OPENROUTER_API_KEY')
    model = os.getenv('OPENROUTER_MODEL') or 'openrouter/free'
    result = dict(status='unavailable', diagnosis=None, requested_model=None, actual_model=None,
                  usage=None, evidence=None)
    try:
        if not key:
            raise Unavailable('missing_credentials')
        if not report['events']:
            raise Unavailable('empty_evidence')
        with httpx.Client(timeout=45, transport=transport) as client:
            caps = capabilities(client, model)
            result['requested_model'] = model
            body, meta = prepare(report, model, caps)
            result['evidence'] = meta
            reply = request(client, 'POST', '/chat/completions', json=body,
                            headers={'Authorization': 'Bearer ' + key})
        if isinstance(reply.get('model'), str):
            result['actual_model'] = reply['model']
        if isinstance(reply.get('usage'), dict):
            result['usage'] = {k: reply['usage'][k] for k in
                               ('prompt_tokens', 'completion_tokens', 'total_tokens')
                               if type(reply['usage'].get(k)) is int} or None
        choice = reply['choices'][0]
        if choice.get('finish_reason') != 'stop':
            if choice.get('finish_reason') in ('length', 'content_filter', 'error'):
                result['finish_reason'] = choice['finish_reason']
            raise Unavailable('incomplete_response')
        result['diagnosis'] = validate(choice['message']['content'], set(meta['selected_event_ids']))
        result['status'] = 'ok'
    except Unavailable as error:
        result['error'] = str(error)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
        result['error'] = 'invalid_response'
    if 'error' in result:
        result['message'] = MESSAGES.get(result['error'], 'OpenRouter could not complete the request. Try later.')
    return result
