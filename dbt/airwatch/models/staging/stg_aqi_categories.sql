select aqi_category_key, category_name, min_aqi, max_aqi, color_hex, advice
from {{ ref('aqi_categories') }}
