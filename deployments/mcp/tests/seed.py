# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import uuid
from datetime import timedelta

from django.utils import timezone
from plane.db.models import APIToken, Issue, Project, ProjectMember, State, User, Workspace, WorkspaceMember


ROLES = {"member": 15, "guest": 5, "removed": 15, "expired": 15, "deactivated": 15}

users = {
    name: User.objects.create(email=f"{name}@ens.etsmtl.ca", username=uuid.uuid4().hex, is_active=True)
    for name in ("owner", "unaccepted", *ROLES)
}
owner = users["owner"]
projects = {}
for slug in ("dronolab", "dronolab-admin"):
    ws = Workspace.objects.create(name=slug, slug=slug, owner=owner)
    project = Project.objects.create(
        name=f"Project of {slug}", identifier=f"T{len(slug)}", workspace=ws, network=2, created_by=owner
    )
    State.objects.create(name="Todo", color="#000", group="unstarted", default=True, project=project, workspace=ws)
    members = {"owner": 20, **(ROLES if slug == "dronolab" else {})}
    for name, role in members.items():
        WorkspaceMember.objects.create(workspace=ws, member=users[name], role=role)
        ProjectMember.objects.create(project=project, member=users[name], role=role, workspace=ws)
    Issue.objects.create(name=f"Kept in {slug}", project=project, workspace=ws, created_by=owner)
    projects[slug] = str(project.id)

keys = {name: APIToken.objects.create(user=user, label="test", user_type=0).token for name, user in users.items()}
APIToken.objects.filter(user=users["expired"]).update(expired_at=timezone.now() - timedelta(days=1))
User.objects.filter(pk=users["deactivated"].pk).update(is_active=False)
print("SEED" + json.dumps({"keys": keys, "projects": projects}))
