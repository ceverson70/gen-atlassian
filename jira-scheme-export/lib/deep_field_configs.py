"""Fetch full field configuration detail (name/description + real field list).

A "field configuration scheme" (see lib/schemes.py) only maps issue type IDs to
field configuration IDs. This module fetches the actual field configuration
objects (name/description) plus the real list of fields inside each one.
"""
from .projects import batch, DEFAULT_BATCH_SIZE


def fetch_field_configurations(client, field_configuration_ids):
    """Fetch full field configuration detail (name/description + real field list) for a
    set of field configuration IDs.

    Returns {field_configuration_id: field_configuration_object} where each object has
    an added "fields" key: the list of FieldConfigurationItem objects for that configuration.

    Dedupes field_configuration_ids first.
    """
    unique_ids = list(dict.fromkeys(field_configuration_ids))

    result = {}
    for chunk in batch(unique_ids, DEFAULT_BATCH_SIZE):
        values = client.get_all_pages("/rest/api/3/fieldconfiguration", {"id": chunk})
        for fc in values:
            result[str(fc.get("id"))] = fc

    for fc_id in unique_ids:
        key = str(fc_id)
        fc = result.get(key)
        fields = client.get_all_pages(f"/rest/api/3/fieldconfiguration/{fc_id}/fields", {})
        if fc is not None:
            fc["fields"] = fields
        else:
            result[key] = {"id": fc_id, "fields": fields}

    return result
