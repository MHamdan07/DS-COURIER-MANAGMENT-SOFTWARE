# Filters for platform module


class SimpleFilter:
    @staticmethod
    def filter_by_params(queryset, params, allowed_fields):
        filter_kwargs = {}
        for param, value in params.items():
            if param in allowed_fields and value is not None and value != "":
                filter_kwargs[param] = value
        return queryset.filter(**filter_kwargs)
