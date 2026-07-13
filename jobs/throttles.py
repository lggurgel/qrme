from rest_framework.throttling import AnonRateThrottle


class UploadRateThrottle(AnonRateThrottle):
    scope = "uploads"
