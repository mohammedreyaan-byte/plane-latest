# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from .analytic import urlpatterns as analytic_urls
from .api import urlpatterns as api_urls
from .asset import urlpatterns as asset_urls
from .cycle import urlpatterns as cycle_urls
from .estimate import urlpatterns as estimate_urls
from .external import urlpatterns as external_urls
from .gmc_features import urlpatterns as gmc_feature_urls
from .intake import urlpatterns as intake_urls
from .integration import urlpatterns as integration_urls
from .issue import urlpatterns as issue_urls
from .issue_type import urlpatterns as issue_type_urls
from .workflow import urlpatterns as workflow_urls
from .report import urlpatterns as report_urls
from .module import urlpatterns as module_urls
from .notification import urlpatterns as notification_urls
from .page import urlpatterns as page_urls
from .page_comment import urlpatterns as page_comment_urls
from .project import urlpatterns as project_urls
from .search import urlpatterns as search_urls
from .state import urlpatterns as state_urls
from .user import urlpatterns as user_urls
from .views import urlpatterns as view_urls
from .webhook import urlpatterns as webhook_urls
from .work_item_templates import urlpatterns as work_item_template_urls
from .workspace import urlpatterns as workspace_urls
from .timezone import urlpatterns as timezone_urls
from .exporter import urlpatterns as exporter_urls

urlpatterns = [
    *analytic_urls,
    *asset_urls,
    *cycle_urls,
    *estimate_urls,
    *external_urls,
    *gmc_feature_urls,
    *work_item_template_urls,
    *intake_urls,
    *integration_urls,
    *issue_urls,
    *issue_type_urls,
    *workflow_urls,
    *report_urls,
    *module_urls,
    *notification_urls,
    *page_urls,
    *page_comment_urls,
    *project_urls,
    *search_urls,
    *state_urls,
    *user_urls,
    *view_urls,
    *workspace_urls,
    *api_urls,
    *webhook_urls,
    *timezone_urls,
    *exporter_urls,
]
