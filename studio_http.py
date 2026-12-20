"""Shared private response policy, independent of the studio application and database."""

from flask import jsonify


PRIVATE_CACHE = 'private, no-store'


def private_response(response):
    """Keep status, streaming body and any endpoint-specific headers intact."""
    response.headers['Cache-Control'] = PRIVATE_CACHE
    return response


def private_json(*args, **kwargs):
    return private_response(jsonify(*args, **kwargs))
