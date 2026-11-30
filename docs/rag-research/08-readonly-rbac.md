# Making production refuse writes from the AI SRE copilot

Research date: 2026-11-16. Scope: how to make the cluster and cloud accounts themselves refuse writes from the local agent, what it costs, and what the org has to decide.

Tags used below: **VERIFIED** = read in a fetched official page during this research. **UNVERIFIED** = from memory, a secondary source, or a truncated page; check before relying on it. **ANALYSIS** = my reasoning from verified facts.

---

## 1. Plain-language summary

- The engineer's personal kubeconfig and cloud SSO login are probably powerful. If the agent runs with them, a hallucinated or injected command can mutate prod. The only control that cannot be talked out of is one enforced by the **credential** (the cluster or cloud refuses the write), not by the agent's code.
- Kubernetes RBAC is **additive**. There are no deny rules ([VERIFIED: RBAC docs](https://kubernetes.io/docs/reference/access-authn-authz/rbac/): "Permissions are purely additive (there are no 'deny' rules)"). So adding a read-only binding to the engineer's *existing* user does not remove their admin rights. The read-only protection only works if the agent authenticates as a **different identity** that has only read rights.
- That means "a personal read-only binding" really means: a **second identity that belongs to the engineer** (a separate user, group, cert, SSO permission set, or role) that the agent alone uses. It is not a shared bot, but it is still a distinct principal in audit logs. Your owner's "no visible automated identity" wish and "the agent cannot write" are partly in tension; see section 7.
- The cheapest durable fix is an SSO permission set (AWS) or an Entra group bound to read-only Kubernetes roles (Azure), plus a **separate kubeconfig file and AWS profile** that contain only that identity. The MCP server is pointed at that file and nothing else.
- If the org refuses any second identity, the fallback is to enforce read-only in the MCP server (typed tools only, get/list verbs), accept that the admin credential is still on disk, and document the residual risk. That fallback is weaker and should be signed off explicitly.

---

## 2. Option-by-option detail

### 2.1 Kubernetes: a personal read-only RBAC binding

**What it is.** A `RoleBinding` (namespace scope) or `ClusterRoleBinding` (cluster scope) that maps a subject (user, group, or service account) to a `Role`/`ClusterRole`. A RoleBinding can point at a ClusterRole, granting it only inside one namespace ([VERIFIED: RBAC docs](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)). The built-in `view` ClusterRole is the usual read-only starting point.

**What `view` excludes.** The `view` role does not read Secrets, and does not read Roles or RoleBindings. Verified for the AKS equivalent: Azure Kubernetes Service RBAC Reader "doesn't allow viewing `Secrets`" and "doesn't allow viewing roles or role bindings" ([VERIFIED: AKS docs](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization)). The upstream `view` ClusterRole behaves the same way per the Kubernetes docs, but I could not read that section in the truncated fetch, so treat the upstream statement as **UNVERIFIED** and check `kubectl describe clusterrole view`.

**What is still leaked even with `view`** (ANALYSIS, based on verified good-practice guidance):
- **Secret-adjacent data via other objects.** Reading Secrets is the obvious leak. The RBAC good-practices page also warns that `list`/`watch` reveal Secret contents ([VERIFIED: RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/): "list and watch access also effectively allow for users to reveal the Secret contents").
- **Pod env vars and describe output.** `kubectl describe pod` and `get pod -o yaml` show env values, which often hold credentials, plus mounted config.
- **ConfigMaps** frequently hold connection strings and tokens.
- **Logs.** `pods/log` is generally readable under `view`; logs can contain PII or tokens.
- **Subresources needing separate grants.** `pods/exec` and `pods/portforward` are write-ish or network-reaching and are not in `view` ([UNVERIFIED: confirm with `kubectl auth can-i --list --as=<ro-user>`]).
- Anything the agent reads goes into the LLM context and may be sent to a model provider. That is a data-egress question for the security team, not only an RBAC question.

**Audit trail and footprint.** The audit log shows the binding's subject. If the subject is the engineer's human user, actions by the agent are indistinguishable from the engineer's own. If it is a distinct human-owned identity (for example, `jdoe-readonly` via a group), the agent's actions are attributable separately. This is the main difference from a service account: a service account is a non-human principal (more footprint, "automated identity" concerns); a second human identity is a human-owned principal, and in most orgs it is just another group membership.

**Who approves / creates it.** Usually the platform team (cluster admins) creates the binding and the identity mapping. In EKS this is an **access entry** managed by whoever owns the cluster and IAM; in AKS it is an Entra role assignment plus optional Kubernetes RBAC; in GKE it is IAM plus in-cluster RBAC. Expect a ticket and a security sign-off for any new prod identity.

**Effort.** Typically small in code (one YAML or one role assignment), but an org change: request, review, and a fallback plan. Days, not hours, in a regulated org. (UNVERIFIED typical duration; based on common practice.)

### 2.2 A separate read-only kubeconfig, and making the MCP server load only that

This is the key mechanic. The agent must never be able to *find* the admin context.

- Put the read-only identity in its **own kubeconfig file** (for example `C:\Users\<you>\.kube\sre-readonly.yaml`) containing exactly one context and one user with a cert/token for the RO identity. Do not merge it into `~/.kube/config`.
- Launch the MCP server with `KUBECONFIG` set to that file only. Do not inherit the shell's `KUBECONFIG` or `~/.kube/config`. Remove `KUBECONFIG`-pointing merges from the agent's environment.
- Have the server assert at startup: run `kubectl auth whoami` (or `SelfSubjectReview`) and `kubectl auth can-i create pods -n <ns>` and `can-i delete deployments`. Refuse to start if any write check returns "yes". This is a **detective self-check, not a guarantee**; the real guarantee is the server-side RBAC.
- Keep the MCP server's client code to `get`/`list`/`watch` via client-go or a typed wrapper. Do not allow arbitrary `kubectl` strings. (This is defense in depth; see section 6.)

### 2.3 Kubernetes user impersonation (`--as`, `impersonate` verb)

**What it is.** A user with the `impersonate` verb can act as another user or group. `kubectl --as` sends an `Impersonate-User` header and `--as-group` sends `Impersonate-Group` ([VERIFIED: K8s user impersonation docs](https://kubernetes.io/docs/reference/access-authn-authz/user-impersonation/): "the impersonating user must have the ability to perform the impersonate verb on the kind of attribute being impersonated"). The verified example grants `impersonate` on `users`, `groups`, `serviceaccounts`.

**How it could help.** The engineer keeps an admin identity, but the agent's requests carry `--as=sre-readonly` (or a ServiceAccount) so the effective permissions are the RO identity's.

**Why it is weak here (ANALYSIS).**
- Impersonation is a *request-level* choice made by the client. The agent process holds the admin credential, so it can simply omit `--as`. Impersonation only adds protection if the admin credential is not available to the agent at all, which defeats the purpose.
- The impersonated identity must be granted to the impersonator, and the impersonator is the engineer, so the engineer's admin account still exists.
- The docs warn that impersonation is not namespace-scoped when granted via ClusterRole ([VERIFIED](https://kubernetes.io/docs/reference/access-authn-authz/user-impersonation/)).
- Members of `system:masters` bypass RBAC entirely and cannot be restricted by bindings ([VERIFIED: RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)). If the engineer is in that group, impersonation protects nothing, and the "read-only" identity is only as safe as the admin path next to it.
- The audit trail records both users, which is good, but the claim is **UNVERIFIED** (the Auditing section was truncated).

**Verdict.** Useful as a *second layer* for a human who already has a separate RO identity (for example, an operator wanting an auditable "read as RO" habit). Not sufficient alone.

### 2.4 AWS

**IAM Identity Center permission sets (the main lever).**
- A permission set is a template of policies; assigning it creates an IAM role per account, and a user can have multiple permission sets, picking which one to use in the access portal or CLI ([VERIFIED: IAM Identity Center permission sets](https://docs.aws.amazon.com/singlesignon/latest/userguide/permissionsetsconcept.html)). The docs explicitly recommend assigning a more restrictive set alongside an admin one.
- So the clean pattern is: the engineer keeps `AdministratorAccess` or `PowerUser` for their own work and gains a **ReadOnly permission set** used only by the agent's AWS profile. Same human, same SSO directory, different role.
- **Caveat (ANALYSIS):** both sessions come from the same SSO login cache on disk. An agent process running as the same OS user can read `~/.aws/sso/cache` and call `sts:AssumeRole` on the admin role if the profile exists. The protection is therefore "the agent's profile only lists the RO role", not "the admin role is unreachable". For real isolation, run the agent under a separate OS user or outside the engineer's profile directory, or use a separate AWS account for the copilot's identity.

**ViewOnlyAccess vs ReadOnlyAccess.**
- `ViewOnlyAccess` is a job-function policy; the full JSON I read lists `Describe*`, `List*`, `Get*` (for some services such as `cloudwatch:Get*`) and no secret-value or SSM parameter read actions ([VERIFIED: ViewOnlyAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/ViewOnlyAccess.html)). Its `eks:` actions are `Describe*`/`List*` only; I did not see `eks:AccessKubernetesApi` in it ([VERIFIED for the listed actions]). Last edited 2026-11-13 per the page, so review the current version before adopting it.
- `ReadOnlyAccess` is broader. The visible part includes `eks:AccessKubernetesApi`, `eks:Describe*`, `eks:List*` ([VERIFIED partial](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/ReadOnlyAccess.html)). Whether it grants `secretsmanager:GetSecretValue`, `ssm:GetParameter` with decryption, or `kms:Decrypt` could not be confirmed (truncated). **UNVERIFIED.** Pull the default version and grep it.
- Practical implication: `ViewOnlyAccess` plus a Kubernetes-side RO binding is the stronger combination for EKS. If the agent needs `eks:AccessKubernetesApi` (to talk to the API at all), that action is present in `ReadOnlyAccess` and must be checked for in `ViewOnlyAccess` before choosing.

**Separate `AWS_PROFILE` for the agent.** Define a profile in the agent's config (for example `[profile sre-readonly]` with `sso_role_name` set to the RO permission set) and set `AWS_PROFILE=sre-readonly` only in the MCP server's environment. Verify with `aws sts get-caller-identity` at startup, and refuse to run if the ARN does not match the RO role name.

**Assume-role with a session policy (further narrowing).**
- Session policies narrow the role's permissions for one session. Effective permissions are the intersection of the role's policies and the session policy. A session policy cannot grant anything the role does not already allow. Explicit denies in the role still win ([VERIFIED: IAM session policies](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_session.html)).
- Limits: inline JSON up to 2,048 characters (excluding whitespace), up to 10 managed policy ARNs, a packed-size limit, and a session duration between 900 seconds and the role maximum ([VERIFIED](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_session.html)).
- Use this to strip anything beyond what the copilot needs (for example, deny `logs:GetLogEvents` if logs are sensitive, or restrict to specific namespaces' resources). **UNVERIFIED:** whether a session policy can be set purely via a CLI profile config; the verified path is an explicit `aws sts assume-role --policy ...` call, which the agent wrapper would have to make.

### 2.5 GCP

- **Impersonated service account (strongest of the GCP options).** A user with `roles/iam.serviceAccountTokenCreator` on a read-only service account can run `gcloud ... --impersonate-service-account=<sa>`, which creates short-lived credentials for that SA ([VERIFIED: GCP service account impersonation](https://docs.cloud.google.com/iam/docs/service-account-impersonation)). Audit logs for impersonated actions include both the principal and the SA, but workloads using attached SAs log only the SA ([VERIFIED](https://docs.cloud.google.com/iam/docs/service-account-impersonation)). This is the cleanest "agent is a separate, read-only principal" model on GCP, and it is the closest equivalent to a Kubernetes impersonation pattern. Note: the engineer still holds the TokenCreator grant, so the same "admin still on disk" caveat applies unless the grant is the only path.
- **Separate gcloud configuration.** A configuration with its own account and project, used only by the MCP server (`CLOUDSDK_ACTIVE_CONFIG_NAME=sre-readonly`). Simpler, but it is still the same human account unless it is a different account.
- **Roles.** `roles/viewer` (basic) and `roles/container.viewer` (GKE). I could not confirm the descriptions from the fetched IAM page (only the filter instructions loaded). **UNVERIFIED:** `roles/viewer` is broad (basic role, read across the project, including many data-reading APIs), so prefer predefined roles. Sources also disagree on whether `container.viewer` or `container.clusterViewer` is required for cluster credentials; check the predefined-role reference.
- **In-cluster access is separate.** A GKE IAM role gates the API; in-cluster objects still need Kubernetes RBAC bindings ([UNVERIFIED secondary sources](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control), search results only). `roles/container.admin` grants Kubernetes API access through IAM alone ([UNVERIFIED](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control)), so check that the engineer does not get it through a group they do not notice.

### 2.6 Azure

- **Azure Kubernetes Service RBAC Reader** (built-in, cluster or namespace scope). Read-only for most namespace objects; no Secrets; no roles or role bindings; can be assigned per namespace ([VERIFIED: AKS Entra ID authorization](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization)). This is the best Kubernetes-side read role on AKS.
- Azure RBAC for Kubernetes authorization must be enabled on the cluster (AKS Automatic has it by default; AKS Standard needs `--enable-azure-rbac`) ([VERIFIED](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization)). If it is off, Kubernetes-side RBAC bindings are the mechanism instead.
- **Azure `Reader`** (subscription/resource scope) gives control-plane read only. **UNVERIFIED** from memory that it has no Kubernetes data-plane actions; confirm in the role definition. Combine with the AKS RBAC Reader role for in-cluster reads.
- **Custom CRD ABAC conditions** (preview) let you restrict custom resource groups/kinds. Verified as preview and "not meant for production use" ([VERIFIED](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization)). Do not depend on it.
- **Entra PIM.** For eligible-but-not-active roles, PIM provides time-bound and approval-based activation, MFA on activation, justification, notifications, and audit history ([VERIFIED: PIM overview](https://learn.microsoft.com/en-us/entra/id-governance/privileged-identity-management/pim-configure)). Applies to Azure resource roles and Entra roles; Kubernetes data-plane access via AKS RBAC roles can be assigned as eligible.

### 2.7 Just-in-time elevation

- **Azure PIM** is verified (above). It is the most mature JIT option in this list. The copilot still needs the engineer to activate a role; the copilot itself should be read-only, so PIM is for the engineer's *write* path, not for the agent. Useful if the org wants "agent is RO by default, human activates write when needed".
- **AWS:** IAM Identity Center has no native PIM equivalent in the pages I read. **UNVERIFIED:** third-party or in-house time-boxed assignment tools; not researched in depth.
- **GCP:** Privileged Access Manager (PAM) provides time-bound grants with approval. **UNVERIFIED** (from memory; not fetched).
- JIT for the agent itself is usually overkill: the agent is a read-only process. JIT matters more for the human's write path, which is also what limits the blast radius of a stolen laptop.

---

## 3. Options table

| # | Option | Stops agent writes at the credential? | Footprint / audit | Who must approve | Effort | Main residual risk |
|---|---|---|---|---|---|---|
| A | Personal RO RoleBinding on engineer's existing user | No (additive; admin rights remain) | Actions attributed to the human | Cluster admin | Low code, low approval | Does not reduce privilege at all if the same user keeps admin |
| B | Second human-owned RO identity (K8s access entry / Entra group / RO SSO permission set), separate kubeconfig + AWS profile | **Yes**, if the agent only ever loads that identity | Separate principal, human-owned, not a bot | Platform + IAM/security | Medium (ticket, RBAC, 1-3 weeks typical, UNVERIFIED) | Admin credential still on disk; agent can find it unless isolated (OS user or separate dir) |
| C | Impersonation (`--as`) from engineer identity to RO identity | Only if admin creds are unreachable to the agent | Audit records both users (UNVERIFIED) | Cluster admin (grant `impersonate`) | Low-medium | Client can drop `--as`; `system:masters` bypasses RBAC |
| D | Impersonated service account (GCP) | Yes, when the SA is the only path | Both principals logged (VERIFIED) | IAM admin | Medium | Engineer retains TokenCreator unless scoped |
| E | AWS ReadOnly/ViewOnly permission set + session policy | Yes for AWS API calls; EKS data plane depends on RBAC | Role session attributed to human SSO user | Identity Center admin | Low-medium | Same SSO cache; EKS access entries decide in-cluster rights |
| F | Azure AKS RBAC Reader (namespace-scoped) + Reader | Yes | Entra principal (human or group) | Subscription/AKS owner | Low-medium | Logs/configmaps/env values still readable |
| G | Azure PIM / GCP PAM JIT for the human write path | Limits standing write rights, not the agent | Strong audit history (Azure, VERIFIED) | Approvers | Medium | Does not protect the agent's read path |
| H | Server-side enforcement only (typed read tools, get/list verbs, startup `can-i` check) on the admin credential | **No**, a bug or injection bypass can still write if the server is compromised | Actions attributed to the human | None | Low-medium dev effort | Full admin credential on disk; relies on code correctness |

**Recommended combination: B (or E/F on the cloud side) plus H as defense in depth.**

---

## 4. Recommended decision path

1. **Measure current access (today, no approval needed).** Run `kubectl auth can-i --list` for the prod contexts and `aws sts get-caller-identity` plus the permission-set name. Record whether the engineer's write access comes from a group, a cluster role, or `system:masters`. This determines whether option A is even meaningful. (If `system:masters`, stop and escalate: no RBAC binding can restrict that user.)
2. **Immediately (no org change):** make the agent use a separate kubeconfig file and a separate AWS profile, even if both still point at the engineer's admin identity. This is cheap and prevents accidental use of `~/.kube/config`. Add the startup `can-i` self-check. Enforce typed read-only tools in the MCP server (option H). Mark this clearly as **not** a security boundary.
3. **Ask the platform/IAM team for option B** (a second human-owned read-only identity). Preferred concrete ask, in order: (a) an AWS ReadOnly-type permission set assigned to the engineer plus, for EKS, an access entry mapped to a read-only Kubernetes group; (b) for AKS, `Azure Kubernetes Service RBAC Reader` at namespace scope; (c) for GKE, a read-only SA with TokenCreator scoped to that SA, or an RO IAM role plus RBAC bindings.
4. **Make the agent's OS/user isolation real** if the org accepts it: run the MCP server under a separate Windows user or at least a separate profile directory without the admin SSO cache. Otherwise document that the admin session is reachable from the agent's process.
5. **Use JIT (PIM / PAM) for the human's write path** if the org wants it; this is a separate request and is not required for the copilot.
6. **If the org says no to any second identity:** proceed with option H only, get an explicit written risk acceptance from the owner and the security team, and make the write blast radius explicit (see section 6).
7. **Revisit in a quarter**: check the `ViewOnlyAccess`/`ReadOnlyAccess` default versions (ViewOnlyAccess changed 2026-11-13) and the AKS built-in role definitions.

---

## 5. Draft ask to a platform / security team

> Subject: Request: a read-only identity for a local SRE assistant (prod clusters + AWS/GCP/Azure reads)
>
> Hi team,
>
> I'm building a read-only assistant that helps me investigate production issues. It runs on my laptop, under my own identity, and it must not be able to change anything in prod. I'd like to make that enforced by our access controls, not only by the code.
>
> What I'm asking for: a **second, read-only identity assigned to me** (not a shared bot or service account), that the assistant alone will use:
> - AWS: a read-only permission set (ViewOnlyAccess or a reviewed ReadOnlyAccess variant), plus EKS access mapped to a read-only Kubernetes group. Please confirm whether `eks:AccessKubernetesApi` is needed and whether secret-value reads are excluded.
> - Kubernetes: a RoleBinding or access entry to the built-in `view` role (or AKS `Azure Kubernetes Service RBAC Reader`) per prod namespace. Secrets must stay unreadable. Please tell me whether pod logs are acceptable.
> - No write verbs, no `pods/exec`, no `pods/portforward`, no impersonation, no membership in `system:masters` or cluster-admin groups.
> - Separately, if available, time-boxed (JIT) elevation for my own write path.
>
> I'll run the assistant with its own kubeconfig file and AWS profile that contain only this identity, and I'll keep my admin credentials out of its environment. I'm happy to share the proposed config and the list of tools the assistant exposes (read-only, get/list only).
>
> Questions for you: (1) Is a second human-owned identity acceptable under our policy, or do you need a different pattern? (2) What audit tagging do you want so these actions are distinguishable from my admin actions? (3) What is the approval path and expected lead time?
>
> Thanks, [name]

---

## 6. Risks and residual exposure

**Risks that remain even with a perfect read-only identity:**
- **Data exposure to the model.** Anything read (logs, configmaps, env vars, describe output) can enter the LLM context and leave the laptop. RBAC does not stop this. Needs a data-handling decision.
- **Secrets via non-Secret objects.** `view` does not expose Secrets directly, but env vars in pod specs, ConfigMaps, logs, and annotations can hold credentials ([RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/) warns about list/watch exposing Secrets).
- **Prompt injection through tool outputs.** Log lines or resource descriptions can contain instructions aimed at the model. Read-only does not stop the model from being misled into recommending a harmful action, which the human then executes with admin rights.
- **Admin credential reachable from the agent process** (options H, and B without OS isolation). Any agent code path that loads the default kubeconfig or the admin SSO cache can write.
- **Engineer-held escalation paths.** `system:masters` membership, `roles/container.admin`, `iam.serviceAccountTokenCreator`, or an unscoped `AdministratorAccess` assignment bypass the read-only identity entirely. Audit these first.
- **Attribution.** If the read-only identity is the human's own, the audit log cannot separate agent reads from the human's reads. Use a distinct identity or an impersonation-based tag.
- **Preview/beta features.** AKS ABAC conditions are preview ([VERIFIED](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization)); do not rely on them.
- **Policy drift.** AWS managed policies change (ViewOnlyAccess edited 2026-11-13). Pin a reviewed version or review diffs periodically.

**If the org says no to a second identity (option H only):**
- The admin credential is on disk and available to the process. A bug, a prompt-injected code path, or a malicious dependency can write to prod.
- Mitigations that remain: typed tools only (no free-form kubectl or aws strings); client-go or SDK calls restricted to get/list/watch; a startup `can-i` self-check that refuses to run if write verbs are allowed; a read-only allowlist of API groups and resources; command logging to a local file; no `exec`/`cp`/`port-forward` tool; no shell tool at all. These reduce but do not eliminate risk.
- Require written sign-off from the owner and security that the residual risk is accepted.

---

## 7. The "no footprint on production" tension

- The owner wants no visible automated identity, which is reasonable. But "no automated identity" and "production cannot be written by the agent" are only compatible if the agent's identity is **the engineer's own** (a second human-owned identity). A bot or service account is the thing they are trying to avoid; a read-only human identity is a different thing and usually needs no new "bot" in the access review.
- The footprint tradeoff is: a second identity adds one more principal per engineer (visible in access reviews), versus zero new principals but full admin rights on the agent's path. Present this as a choice to the owner, with the second option's residual risk written down.
- Recommended framing: "The copilot uses a read-only identity that belongs to me, the same way my laptop uses my normal identity. It is not a bot. It is tagged in audit logs so reads by the assistant are distinguishable from my admin actions."

---

## Source URLs

- Kubernetes RBAC: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
- Kubernetes RBAC good practices: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
- Kubernetes user impersonation: https://kubernetes.io/docs/reference/access-authn-authz/user-impersonation/
- AWS IAM Identity Center permission sets: https://docs.aws.amazon.com/singlesignon/latest/userguide/permissionsetsconcept.html
- AWS IAM session policies: https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_session.html
- AWS ViewOnlyAccess: https://docs.aws.amazon.com/aws-managed-policy/latest/reference/ViewOnlyAccess.html
- AWS ReadOnlyAccess: https://docs.aws.amazon.com/aws-managed-policy/latest/reference/ReadOnlyAccess.html
- GCP service account impersonation: https://docs.cloud.google.com/iam/docs/service-account-impersonation
- GCP IAM roles (not loaded; search only): https://docs.cloud.google.com/iam/docs/understanding-roles
- GKE access control (search result, secondary): https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control
- AKS Entra ID authorization for Kubernetes API: https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization
- Entra PIM overview: https://learn.microsoft.com/en-us/entra/id-governance/privileged-identity-management/pim-configure

## Gaps to close before deciding

1. Read the upstream Kubernetes `view` ClusterRole definition in a live cluster (`kubectl get clusterrole view -o yaml`) and confirm `pods/exec`/`portforward` exclusion.
2. Pull `ReadOnlyAccess` default version and grep for `secretsmanager`, `ssm:GetParameter`, `kms:Decrypt`.
3. Confirm GCP `roles/viewer` and `roles/container.viewer` / `container.clusterViewer` in the predefined-roles reference.
4. Confirm Azure `Reader` has no data-plane actions in its role definition.
5. Confirm the audit-log fields for K8s impersonation (`user` vs `impersonatedUser`) on your cluster's audit policy.
