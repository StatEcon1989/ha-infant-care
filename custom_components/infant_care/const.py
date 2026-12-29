DOMAIN = "infant_care"
TITLE = "Infant Care"

STORAGE_KEY = DOMAIN
STORAGE_VERSION = 4
PLATFORMS = ("sensor", "binary_sensor")
CARD_URL_PATH = "/infant_care/card"
TIMER_MANAGER_KEY = f"{DOMAIN}_timer_manager"
ALERT_MANAGER_KEY = f"{DOMAIN}_alert_manager"

CONF_ALERT_TARGETS = "alert_targets"
CONF_CAREGIVER = "caregiver"
CONF_CHILD_ID = "child_id"
CONF_COMMENT = "comment"
CONF_DATE_OF_BIRTH = "date_of_birth"
CONF_DEHYDRATION_WINDOW = "dehydration_window"
CONF_DURATION = "duration"
CONF_ESCALATION_TARGET = "escalation_target"
CONF_ESCALATION_WINDOW = "escalation_window"
CONF_EVENT_ID = "event_id"
CONF_EVENT_FILTER = "event_type"
CONF_EVENT_TYPE = "type"
CONF_FEVER_THRESHOLD = "fever_threshold"
CONF_FIELDS = "fields"
CONF_LABEL = "label"
CONF_TARGET = "target"
CONF_TIMER_ID = "timer_id"
CONF_TIMESTAMP = "timestamp"

SERVICE_LOG_EVENT = "log_event"
SERVICE_UPDATE_EVENT = "update_event"
SERVICE_DELETE_EVENT = "delete_event"
SERVICE_START_TIMER = "start_timer"
SERVICE_SNOOZE_TIMER = "snooze_timer"
SERVICE_CANCEL_TIMER = "cancel_timer"
SERVICE_PAUSE_TIMER = "pause_timer"
SERVICE_RESUME_TIMER = "resume_timer"
SERVICE_ACKNOWLEDGE_TIMER = "acknowledge_timer"

EVENT_CARE_EVENT_LOGGED = f"{DOMAIN}_event_logged"
EVENT_TIMER_FIRED = f"{DOMAIN}_timer_fired"
EVENT_ALERT_TRIGGERED = f"{DOMAIN}_alert_triggered"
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

ALERT_TYPE_FEVER = "fever"
ALERT_TYPE_DEHYDRATION = "dehydration"

DEFAULT_LANGUAGE = "de"
SUPPORTED_LANGUAGES = ("de",)
DEFAULT_FEVER_THRESHOLD = 38.0
DEFAULT_DEHYDRATION_WINDOW = 6
DEFAULT_CAREGIVER = "system"
DEFAULT_SNOOZE_DURATION = 60
DEFAULT_ESCALATION_WINDOW = 300

TIMER_STATUS_RUNNING = "running"
TIMER_STATUS_PAUSED = "paused"
TIMER_STATUS_FIRED = "fired"
TIMER_STATUS_SNOOZED = "snoozed"
TIMER_STATUSES = (
    TIMER_STATUS_RUNNING,
    TIMER_STATUS_PAUSED,
    TIMER_STATUS_FIRED,
    TIMER_STATUS_SNOOZED,
)
