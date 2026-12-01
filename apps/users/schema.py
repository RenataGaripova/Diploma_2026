# Third party modules
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class ActiveUserJWTScheme(SimpleJWTScheme):
    """
    Describes ActiveUserJWTAuthentication in the OpenAPI schema as Bearer JWT.

    drf-spectacular knows only the original JWTAuthentication and does not
    match its subclasses, so without this extension secured endpoints would
    have no security scheme in Swagger.
    """

    target_class = "apps.users.authentication.ActiveUserJWTAuthentication"
