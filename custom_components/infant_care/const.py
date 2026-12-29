DOMAIN = "infant_care"
TITLE = "Infant Care"

STORAGE_KEY = DOMAIN
STORAGE_VERSION = 2
PLATFORMS = ("sensor",)
CARD_URL_PATH = "/infant_care/card"

CONF_CAREGIVER = "caregiver"
CONF_CHILD_ID = "child_id"
CONF_COMMENT = "comment"
CONF_DATE_OF_BIRTH = "date_of_birth"
CONF_DEHYDRATION_WINDOW = "dehydration_window"
CONF_EVENT_ID = "event_id"
CONF_EVENT_FILTER = "event_type"
CONF_EVENT_TYPE = "type"
CONF_FEVER_THRESHOLD = "fever_threshold"
CONF_FIELDS = "fields"
CONF_TIMESTAMP = "timestamp"

SERVICE_LOG_EVENT = "log_event"
SERVICE_UPDATE_EVENT = "update_event"
SERVICE_DELETE_EVENT = "delete_event"

EVENT_CARE_EVENT_LOGGED = f"{DOMAIN}_event_logged"
WS_TYPE_CONFIG_GET = "infant_care/config/get"
WS_TYPE_EVENTS_LIST = "infant_care/events/list"

EVENT_TYPE_DIAPER = "diaper"
EVENT_TYPE_TEMPERATURE = "temperature"
EVENT_TYPE_WEIGHT = "weight"
EVENT_TYPE_HEIGHT = "height"
EVENT_TYPE_MEDICATION = "medication"
EVENT_TYPE_BREASTFEEDING = "breastfeeding"
EVENT_TYPE_BOTTLE = "bottle"
EVENT_TYPE_SOLIDS = "solids"
EVENT_TYPE_SLEEP = "sleep"
EVENT_TYPES = (
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_TEMPERATURE,
    EVENT_TYPE_WEIGHT,
    EVENT_TYPE_HEIGHT,
    EVENT_TYPE_MEDICATION,
    EVENT_TYPE_BREASTFEEDING,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_SOLIDS,
    EVENT_TYPE_SLEEP,
)

DIAPER_STATES = ("wet", "dirty", "both")
TEMPERATURE_SITES = ("axillary", "forehead", "rectal", "ear")
BREASTFEEDING_SIDES = ("left", "right", "both")

DEFAULT_LANGUAGE = "de"
SUPPORTED_LANGUAGES = ("de",)
DEFAULT_FEVER_THRESHOLD = 38.0
DEFAULT_DEHYDRATION_WINDOW = 6
DEFAULT_CAREGIVER = "system"
