from django.urls import path

from datenstrecke.projects.apis.branches import BranchCreateApi, BranchDeleteApi, BranchListApi, BranchUpdateApi
from datenstrecke.projects.apis.changes import ChangeGetApi
from datenstrecke.projects.apis.commits import CommitCreateApi, CommitListApi, CommitRevertApi
from datenstrecke.projects.apis.copies import ProjectCopyApi
from datenstrecke.projects.apis.demos import DemoOpenApi
from datenstrecke.projects.apis.exports import ProjectExportApi
from datenstrecke.projects.apis.files import AgentsFileGetApi, FileGetApi, FileListApi, FileMergeApi, FlowFileListApi
from datenstrecke.projects.apis.health import HealthGetApi
from datenstrecke.projects.apis.merge_requests import MergeRequestSetApi
from datenstrecke.projects.apis.projects import (
    ProjectCreateApi,
    ProjectDeleteApi,
    ProjectGetApi,
    ProjectListApi,
    ProjectUpdateApi,
)
from datenstrecke.projects.apis.remotes import ProjectSyncApi, RemoteGetApi
from datenstrecke.projects.apis.reviews import BranchApproveApi, ReviewAskApi, ReviewRefuseApi, ReviewWithdrawApi
from datenstrecke.projects.apis.uploads import UploadCreateApi, UploadDeleteApi, UploadListApi

urlpatterns = [
    # Not below `projects`, where it would take the place of a project with this key.
    path("demo/open", DemoOpenApi.as_view(), name="demo-open"),
    path("projects", ProjectListApi.as_view(), name="project-list"),
    path("projects/create", ProjectCreateApi.as_view(), name="project-create"),
    path("projects/<slug:project>", ProjectGetApi.as_view(), name="project-get"),
    path("projects/<slug:project>/health", HealthGetApi.as_view(), name="health-get"),
    path("projects/<slug:project>/update", ProjectUpdateApi.as_view(), name="project-update"),
    path("projects/<slug:project>/copy", ProjectCopyApi.as_view(), name="project-copy"),
    path("projects/<slug:project>/sync", ProjectSyncApi.as_view(), name="project-sync"),
    path("projects/<slug:project>/remote", RemoteGetApi.as_view(), name="remote-get"),
    path("projects/<slug:project>/export", ProjectExportApi.as_view(), name="project-export"),
    path("projects/<slug:project>/delete", ProjectDeleteApi.as_view(), name="project-delete"),
    path("projects/<slug:project>/branches", BranchListApi.as_view(), name="branch-list"),
    path("projects/<slug:project>/branches/create", BranchCreateApi.as_view(), name="branch-create"),
    path("projects/<slug:project>/branches/update", BranchUpdateApi.as_view(), name="branch-update"),
    path("projects/<slug:project>/branches/delete", BranchDeleteApi.as_view(), name="branch-delete"),
    path("projects/<slug:project>/files", FileListApi.as_view(), name="file-list"),
    path("projects/<slug:project>/files/merge", FileMergeApi.as_view(), name="file-merge"),
    path("projects/<slug:project>/files/<path:path>", FileGetApi.as_view(), name="file-get"),
    path("projects/<slug:project>/agents-file", AgentsFileGetApi.as_view(), name="agents-file-get"),
    path("projects/<slug:project>/flow-files", FlowFileListApi.as_view(), name="flow-file-list"),
    path("projects/<slug:project>/history", CommitListApi.as_view(), name="commit-list"),
    path("projects/<slug:project>/commits", CommitCreateApi.as_view(), name="commit-create"),
    path("projects/<slug:project>/commits/revert", CommitRevertApi.as_view(), name="commit-revert"),
    path("projects/<slug:project>/change", ChangeGetApi.as_view(), name="change-get"),
    path("projects/<slug:project>/branches/approve", BranchApproveApi.as_view(), name="branch-approve"),
    path("projects/<slug:project>/reviews/ask", ReviewAskApi.as_view(), name="review-ask"),
    path("projects/<slug:project>/reviews/withdraw", ReviewWithdrawApi.as_view(), name="review-withdraw"),
    path("projects/<slug:project>/reviews/refuse", ReviewRefuseApi.as_view(), name="review-refuse"),
    path("projects/<slug:project>/merge-request", MergeRequestSetApi.as_view(), name="merge-request-set"),
    path("projects/<slug:project>/uploads", UploadListApi.as_view(), name="upload-list"),
    path("projects/<slug:project>/uploads/create", UploadCreateApi.as_view(), name="upload-create"),
    path("projects/<slug:project>/uploads/delete", UploadDeleteApi.as_view(), name="upload-delete"),
]
