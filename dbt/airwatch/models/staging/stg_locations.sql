select location_id, province_name, admin_center, latitude, longitude, region
from {{ ref('locations') }}
