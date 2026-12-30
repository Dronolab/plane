# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json, uuid
from plane.db.models import *
def user(n):
    return User.objects.create(email=f"{n}@ens.etsmtl.ca", username=uuid.uuid4().hex, is_active=True)
def key(u): return APIToken.objects.create(user=u, label="t", user_type=0).token
o,m,g,x,r=[user(n) for n in ("owner","member","guest","unaccepted","removed")]
pid={}
for slug in ("dronolab","dronolab-admin"):
    w=Workspace.objects.create(name=slug, slug=slug, owner=o)
    WorkspaceMember.objects.create(workspace=w, member=o, role=20)
    p=Project.objects.create(name="P "+slug, identifier="T"+str(len(slug)), workspace=w, network=2, created_by=o)
    State.objects.create(name="Todo", color="#000", group="unstarted", default=True, project=p, workspace=w)
    ProjectMember.objects.create(project=p, member=o, role=20, workspace=w)
    pid[slug]=str(p.id)
    if slug=="dronolab":
        for u,role in ((m,15),(g,5),(r,15)):
            WorkspaceMember.objects.create(workspace=w, member=u, role=role); ProjectMember.objects.create(project=p, member=u, role=role, workspace=w)
print("SEED"+json.dumps({"keys":{n:key(u) for n,u in zip(("owner","member","guest","unaccepted","removed"),(o,m,g,x,r))},"pid":pid}))
