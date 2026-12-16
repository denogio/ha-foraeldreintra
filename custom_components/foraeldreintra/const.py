DOMAIN = "foraeldreintra"

CONF_SCHOOL_URL = "school_url"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"

PLATFORMS = ["sensor", "calendar", "event"]

# Options
OPT_SELECTED_CHILDREN = "selected_children"

# Lektier
OPT_SHOW_HOMEWORK_SENSORS = "show_homework_sensors"
DEFAULT_SHOW_HOMEWORK_SENSORS = True

OPT_ADD_HOMEWORK_MARKDOWN = "add_homework_markdown"
DEFAULT_ADD_HOMEWORK_MARKDOWN = False

# Skoleskema/timetable (separat fra ugeplan)
OPT_SHOW_TIMETABLE_SENSORS = "show_timetable_sensors"
DEFAULT_SHOW_TIMETABLE_SENSORS = True

OPT_SHOW_TIMETABLE_CALENDARS = "show_timetable_calendars"
DEFAULT_SHOW_TIMETABLE_CALENDARS = True

# Legacy option keys from v2.2.0-v2.3.0.
LEGACY_OPT_SHOW_SCHEDULE_SENSORS = "show_schedule_sensors"
LEGACY_OPT_SHOW_SCHEDULE_CALENDARS = "show_schedule_calendars"

# Ugeplan - sensorer
OPT_SHOW_WEEKPLAN_SENSORS = "show_weekplan_sensors"
DEFAULT_SHOW_WEEKPLAN_SENSORS = True

OPT_SHOW_WEEKPLAN_GENERAL_SENSORS = "show_weekplan_general_sensors"
DEFAULT_SHOW_WEEKPLAN_GENERAL_SENSORS = False

OPT_SHOW_WEEKPLAN_FOCUS_SENSORS = "show_weekplan_focus_sensors"
DEFAULT_SHOW_WEEKPLAN_FOCUS_SENSORS = False

OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS = "show_weekplan_schedule_sensors"
DEFAULT_SHOW_WEEKPLAN_SCHEDULE_SENSORS = False

# Ugeplan - indhold i samlet ugeplan
OPT_INCLUDE_WEEKPLAN_GENERAL = "include_weekplan_general"
DEFAULT_INCLUDE_WEEKPLAN_GENERAL = True

OPT_INCLUDE_WEEKPLAN_FOCUS = "include_weekplan_focus"
DEFAULT_INCLUDE_WEEKPLAN_FOCUS = True

OPT_INCLUDE_WEEKPLAN_SCHEDULE = "include_weekplan_schedule"
DEFAULT_INCLUDE_WEEKPLAN_SCHEDULE = True

# Markdown
OPT_ADD_WEEKPLAN_MARKDOWN = "add_weekplan_markdown"
DEFAULT_ADD_WEEKPLAN_MARKDOWN = True

# Tilpasning
OPT_SUBJECT_ALIASES = "subject_aliases"
DEFAULT_SUBJECT_ALIASES = ""

OPT_TEACHER_ALIASES = "teacher_aliases"
DEFAULT_TEACHER_ALIASES = ""

OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD = "hidden_timetable_subjects_by_child"
DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD: dict[str, list[str]] = {}

# Legacy positive participation option from v2.4.1-v2.4.3.
LEGACY_OPT_OPTIONAL_TIMETABLE_SUBJECTS_BY_CHILD = "optional_timetable_subjects_by_child"

# Intern fast polling
DEFAULT_SCAN_INTERVAL_MINUTES = 60

# Afledte lektier fra ugeplan
OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED = "weekplan_derived_homework_enabled"
DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED = False

OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS = "weekplan_derived_homework_keywords"
DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS = []

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}_homework_status"

DATA_HOMEWORK_STATUS_STORE = "homework_status_store"

# 3.0: messages, school calendar, monthly plans, weekplan tasks
OPT_SHOW_MESSAGES = "show_messages"
OPT_SHOW_SCHOOL_CALENDAR = "show_school_calendar"
OPT_SHOW_MONTHLY_PLANS = "show_monthly_plans"
OPT_SHOW_WEEKPLAN_TASKS = "show_weekplan_tasks"

OPT_WEEKPLAN_LLM_ENTITY = "weekplan_llm_entity"
OPT_WEEKPLAN_LLM_MODE = "weekplan_llm_mode"
LLM_MODE_OFF = "off"
LLM_MODE_FALLBACK = "fallback"
LLM_MODE_ALWAYS = "always"
DEFAULT_WEEKPLAN_LLM_MODE = LLM_MODE_OFF

DEFAULT_EXTRAS_SCAN_INTERVAL_MINUTES = 180
DEFAULT_MESSAGES_LIMIT = 15
DEFAULT_CALENDAR_DAYS = 120

DATA_COORDINATOR = "coordinator"
DATA_EXTRAS = "extras"

EVENT_NEW_ITEM = f"{DOMAIN}_new_item"
SEEN_STORAGE_KEY = f"{DOMAIN}_seen"
