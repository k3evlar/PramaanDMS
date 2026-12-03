# ZAP Scanning Report

ZAP by [Checkmarx](https://checkmarx.com/).


## Summary of Alerts

| Risk Level | Number of Alerts |
| --- | --- |
| High | 0 |
| Medium | 0 |
| Low | 2 |
| Informational | 5 |




## Insights

| Level | Reason | Site | Description | Statistic |
| --- | --- | --- | --- | --- |
| Info | Informational | https://host.docker.internal:8443 | Percentage of responses with status code 2xx | 3 % |
| Info | Informational | https://host.docker.internal:8443 | Percentage of responses with status code 4xx | 96 % |
| Info | Informational | https://host.docker.internal:8443 | Percentage of endpoints with content type application/json | 98 % |
| Info | Informational | https://host.docker.internal:8443 | Percentage of endpoints with content type text/html | 1 % |
| Info | Informational | https://host.docker.internal:8443 | Percentage of endpoints with method GET | 57 % |
| Info | Informational | https://host.docker.internal:8443 | Percentage of endpoints with method POST | 42 % |
| Info | Informational | https://host.docker.internal:8443 | Count of total endpoints | 80    |
| Info | Informational | https://host.docker.internal:8443 | Percentage of slow responses | 6 % |







## Alerts

| Name | Risk Level | Number of Instances |
| --- | --- | --- |
| Cross-Origin-Resource-Policy Header Missing or Invalid | Low | 3 |
| Unexpected Content-Type was returned | Low | 1 |
| A Client Error response code was returned by the server | Informational | 77 |
| Authentication Request Identified | Informational | 1 |
| Non-Storable Content | Informational | Systemic |
| Re-examine Cache-control Directives | Informational | 3 |
| Storable and Cacheable Content | Informational | 1 |




## Alert Detail



### [ Cross-Origin-Resource-Policy Header Missing or Invalid ](https://www.zaproxy.org/docs/alerts/90004/)



##### Low (Medium)

### Description

Cross-Origin-Resource-Policy header is an opt-in header designed to counter side-channels attacks like Spectre. Resource should be specifically set as shareable amongst different origins.

* URL: https://host.docker.internal:8443/api/health/live
  * Node Name: `https://host.docker.internal:8443/api/health/live`
  * Method: `GET`
  * Parameter: `Cross-Origin-Resource-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/public-keys
  * Node Name: `https://host.docker.internal:8443/api/ledger/public-keys`
  * Method: `GET`
  * Parameter: `Cross-Origin-Resource-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/seal/public-keys
  * Node Name: `https://host.docker.internal:8443/api/seal/public-keys`
  * Method: `GET`
  * Parameter: `Cross-Origin-Resource-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``


Instances: 3

### Solution

Ensure that the application/web server sets the Cross-Origin-Resource-Policy header appropriately, and that it sets the Cross-Origin-Resource-Policy header to 'same-origin' for all web pages.
'same-site' is considered as less secured and should be avoided.
If resources must be shared, set the header to 'cross-origin'.
If possible, ensure that the end user uses a standards-compliant and modern web browser that supports the Cross-Origin-Resource-Policy header (https://caniuse.com/mdn-http_headers_cross-origin-resource-policy).

### Reference


* [ https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cross-Origin-Embedder-Policy ](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cross-Origin-Embedder-Policy)


#### CWE Id: [ 693 ](https://cwe.mitre.org/data/definitions/693.html)


#### WASC Id: 14

#### Source ID: 3

### [ Unexpected Content-Type was returned ](https://www.zaproxy.org/docs/alerts/100001/)



##### Low (High)

### Description

A Content-Type of text/html was returned by the server.
This is not one of the types expected to be returned by an API.
Raised by the 'Alert on Unexpected Content Types' script

* URL: https://host.docker.internal:8443/api/health
  * Node Name: `https://host.docker.internal:8443/api/health`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `text/html`
  * Other Info: ``


Instances: 1

### Solution



### Reference




#### Source ID: 4

### [ A Client Error response code was returned by the server ](https://www.zaproxy.org/docs/alerts/100000/)



##### Informational (High)

### Description

A response code of 404 was returned by the server.
This may indicate that the application is failing to handle unexpected input correctly.
Raised by the 'Alert on HTTP Response Code Error' script

* URL: https://host.docker.internal:8443/api/admin/health
  * Node Name: `https://host.docker.internal:8443/api/admin/health`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/admin/users
  * Node Name: `https://host.docker.internal:8443/api/admin/users`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/approvals%3Fstatus=
  * Node Name: `https://host.docker.internal:8443/api/approvals (status)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/approvals/request_id
  * Node Name: `https://host.docker.internal:8443/api/approvals/request_id`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/me
  * Node Name: `https://host.docker.internal:8443/api/auth/me`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/sessions
  * Node Name: `https://host.docker.internal:8443/api/auth/sessions`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/cases
  * Node Name: `https://host.docker.internal:8443/api/cases`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/cases/case_id/documents
  * Node Name: `https://host.docker.internal:8443/api/cases/case_id/documents`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/cases/case_id/members
  * Node Name: `https://host.docker.internal:8443/api/cases/case_id/members`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/custody/events%3Fevent_type=&actor=&case_id=&document_id=&since=&until=&limit=100&offset=0
  * Node Name: `https://host.docker.internal:8443/api/custody/events (actor,case_id,document_id,event_type,limit,offset,since,until)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents%3Flimit=20
  * Node Name: `https://host.docker.internal:8443/api/documents (limit)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/custody%3Flimit=500&offset=0
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/custody (limit,offset)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/ocr-jobs
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/ocr-jobs`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/qr-copies
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/qr-copies`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/qr-copy-requests
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/qr-copy-requests`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/reports
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/reports`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/tamper-window%3Fcopy_id=
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/tamper-window (copy_id)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/tamper-window/proofs/10
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/tamper-window/proofs/10`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/verifications
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/verifications`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions/10/pages/10
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions/10/pages/10`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions/10/seal
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions/10/seal`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/health
  * Node Name: `https://host.docker.internal:8443/api/health`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `404`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/alerts%3Flimit=100
  * Node Name: `https://host.docker.internal:8443/api/ledger/alerts (limit)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/entries%3Fstart=0&end=
  * Node Name: `https://host.docker.internal:8443/api/ledger/entries (end,start)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/proof/consistency%3Ffirst=10&second=10
  * Node Name: `https://host.docker.internal:8443/api/ledger/proof/consistency (first,second)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/proof/inclusion%3Findex=10&size=
  * Node Name: `https://host.docker.internal:8443/api/ledger/proof/inclusion (index,size)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/tree-head
  * Node Name: `https://host.docker.internal:8443/api/ledger/tree-head`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/tree-heads%3Flimit=100&offset=0
  * Node Name: `https://host.docker.internal:8443/api/ledger/tree-heads (limit,offset)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ocr-jobs/job_id
  * Node Name: `https://host.docker.internal:8443/api/ocr-jobs/job_id`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ocr-jobs/job_id/fields
  * Node Name: `https://host.docker.internal:8443/api/ocr-jobs/job_id/fields`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ocr-jobs/job_id/result
  * Node Name: `https://host.docker.internal:8443/api/ocr-jobs/job_id/result`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/public/checks/token
  * Node Name: `https://host.docker.internal:8443/api/public/checks/token`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `404`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/qr-copies/copy_id/download
  * Node Name: `https://host.docker.internal:8443/api/qr-copies/copy_id/download`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/qr-copy-requests%3Flimit=50
  * Node Name: `https://host.docker.internal:8443/api/qr-copy-requests (limit)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/reports%3Flimit=100
  * Node Name: `https://host.docker.internal:8443/api/reports (limit)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/reports/report_id
  * Node Name: `https://host.docker.internal:8443/api/reports/report_id`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/reports/report_id/download
  * Node Name: `https://host.docker.internal:8443/api/reports/report_id/download`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/reports/report_id/verify
  * Node Name: `https://host.docker.internal:8443/api/reports/report_id/verify`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/verifications%3Flimit=20&verdict=
  * Node Name: `https://host.docker.internal:8443/api/verifications (limit,verdict)`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/verifications/verification_id
  * Node Name: `https://host.docker.internal:8443/api/verifications/verification_id`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/verifications/verification_id/pages/10
  * Node Name: `https://host.docker.internal:8443/api/verifications/verification_id/pages/10`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/verifications/verification_id/values
  * Node Name: `https://host.docker.internal:8443/api/verifications/verification_id/values`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/admin/users/username/disable
  * Node Name: `https://host.docker.internal:8443/api/admin/users/username/disable`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/admin/users/username/enable
  * Node Name: `https://host.docker.internal:8443/api/admin/users/username/enable`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/admin/users/username/role
  * Node Name: `https://host.docker.internal:8443/api/admin/users/username/role ()({role})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/admin/users/username/unlock
  * Node Name: `https://host.docker.internal:8443/api/admin/users/username/unlock`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/approvals
  * Node Name: `https://host.docker.internal:8443/api/approvals ()({action,target,reason,params:{John Doe},case_id})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/approvals/request_id/approve
  * Node Name: `https://host.docker.internal:8443/api/approvals/request_id/approve ()({note})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/approvals/request_id/cancel
  * Node Name: `https://host.docker.internal:8443/api/approvals/request_id/cancel`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/approvals/request_id/execute
  * Node Name: `https://host.docker.internal:8443/api/approvals/request_id/execute`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/approvals/request_id/reject
  * Node Name: `https://host.docker.internal:8443/api/approvals/request_id/reject ()({note})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/backup-codes
  * Node Name: `https://host.docker.internal:8443/api/auth/backup-codes ()({code})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/enrol/confirm
  * Node Name: `https://host.docker.internal:8443/api/auth/enrol/confirm ()({code})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/enrol/start
  * Node Name: `https://host.docker.internal:8443/api/auth/enrol/start`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/login
  * Node Name: `https://host.docker.internal:8443/api/auth/login ()({username,password})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/logout
  * Node Name: `https://host.docker.internal:8443/api/auth/logout`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/logout-all
  * Node Name: `https://host.docker.internal:8443/api/auth/logout-all`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/mfa
  * Node Name: `https://host.docker.internal:8443/api/auth/mfa ()({code})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/password
  * Node Name: `https://host.docker.internal:8443/api/auth/password ()({current_password,new_password})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/sessions/session_id/end
  * Node Name: `https://host.docker.internal:8443/api/auth/sessions/session_id/end ()({current_password})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `403`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/cases
  * Node Name: `https://host.docker.internal:8443/api/cases ()({title})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/cases/case_id/documents
  * Node Name: `https://host.docker.internal:8443/api/cases/case_id/documents ()(multipart:file,doc_type,title)`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/cases/case_id/members
  * Node Name: `https://host.docker.internal:8443/api/cases/case_id/members ()({user_id,role})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/legal-hold
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/legal-hold ()({reason})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions ()(multipart:file,reason)`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions/10/ocr
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions/10/ocr`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions/10/qr-copies
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions/10/qr-copies ()({reason})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions/10/qr-copy-requests
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions/10/qr-copy-requests ()({reason})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions/10/section-63-draft
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions/10/section-63-draft`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/documents/document_id/versions/10/verify
  * Node Name: `https://host.docker.internal:8443/api/documents/document_id/versions/10/verify ()(multipart:files,redacted)`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/check
  * Node Name: `https://host.docker.internal:8443/api/ledger/check`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/public/checks
  * Node Name: `https://host.docker.internal:8443/api/public/checks ()(multipart:files)`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `422`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/qr-copy-requests/qr_request_id/decline
  * Node Name: `https://host.docker.internal:8443/api/qr-copy-requests/qr_request_id/decline ()({note})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/qr-copy-requests/qr_request_id/issue
  * Node Name: `https://host.docker.internal:8443/api/qr-copy-requests/qr_request_id/issue ()({reason})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/verifications/verification_id/report
  * Node Name: `https://host.docker.internal:8443/api/verifications/verification_id/report`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/verifications/verification_id/rerun
  * Node Name: `https://host.docker.internal:8443/api/verifications/verification_id/rerun`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `401`
  * Other Info: ``


Instances: 77

### Solution



### Reference



#### CWE Id: [ 388 ](https://cwe.mitre.org/data/definitions/388.html)


#### WASC Id: 20

#### Source ID: 4

### [ Authentication Request Identified ](https://www.zaproxy.org/docs/alerts/10111/)



##### Informational (High)

### Description

The given request has been identified as an authentication request. The 'Other Info' field contains a set of key=value lines which identify any relevant fields. If the request is in a context which has an Authentication Method set to "Auto-Detect" then this rule will change the authentication to match the request identified.

* URL: https://host.docker.internal:8443/api/auth/login
  * Node Name: `https://host.docker.internal:8443/api/auth/login ()({username,password})`
  * Method: `POST`
  * Parameter: `username`
  * Attack: ``
  * Evidence: `password`
  * Other Info: `userParam=username
userValue=John Doe
passwordParam=password`


Instances: 1

### Solution

This is an informational alert rather than a vulnerability and so there is nothing to fix.

### Reference


* [ https://www.zaproxy.org/docs/desktop/addons/authentication-helper/auth-req-id/ ](https://www.zaproxy.org/docs/desktop/addons/authentication-helper/auth-req-id/)



#### Source ID: 3

### [ Non-Storable Content ](https://www.zaproxy.org/docs/alerts/10049/)



##### Informational (Medium)

### Description

The response contents are not storable by caching components such as proxy servers. If the response does not contain sensitive, personal or user-specific information, it may benefit from being stored and cached, to improve performance.

* URL: https://host.docker.internal:8443/api/auth/sessions
  * Node Name: `https://host.docker.internal:8443/api/auth/sessions`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/enrol/confirm
  * Node Name: `https://host.docker.internal:8443/api/auth/enrol/confirm ()({code})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/enrol/start
  * Node Name: `https://host.docker.internal:8443/api/auth/enrol/start`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/logout-all
  * Node Name: `https://host.docker.internal:8443/api/auth/logout-all`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/auth/password
  * Node Name: `https://host.docker.internal:8443/api/auth/password ()({current_password,new_password})`
  * Method: `POST`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``

Instances: Systemic


### Solution

The content may be marked as storable by ensuring that the following conditions are satisfied:
The request method must be understood by the cache and defined as being cacheable ("GET", "HEAD", and "POST" are currently defined as cacheable)
The response status code must be understood by the cache (one of the 1XX, 2XX, 3XX, 4XX, or 5XX response classes are generally understood)
The "no-store" cache directive must not appear in the request or response header fields
For caching by "shared" caches such as "proxy" caches, the "private" response directive must not appear in the response
For caching by "shared" caches such as "proxy" caches, the "Authorization" header field must not appear in the request, unless the response explicitly allows it (using one of the "must-revalidate", "public", or "s-maxage" Cache-Control response directives)
In addition to the conditions above, at least one of the following conditions must also be satisfied by the response:
It must contain an "Expires" header field
It must contain a "max-age" response directive
For "shared" caches such as "proxy" caches, it must contain a "s-maxage" response directive
It must contain a "Cache Control Extension" that allows it to be cached
It must have a status code that is defined as cacheable by default (200, 203, 204, 206, 300, 301, 404, 405, 410, 414, 501).

### Reference


* [ https://datatracker.ietf.org/doc/html/rfc7234 ](https://datatracker.ietf.org/doc/html/rfc7234)
* [ https://datatracker.ietf.org/doc/html/rfc7231 ](https://datatracker.ietf.org/doc/html/rfc7231)
* [ https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html ](https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html)


#### CWE Id: [ 524 ](https://cwe.mitre.org/data/definitions/524.html)


#### WASC Id: 13

#### Source ID: 3

### [ Re-examine Cache-control Directives ](https://www.zaproxy.org/docs/alerts/10015/)



##### Informational (Low)

### Description

The cache-control header has not been set properly or is missing, allowing the browser and proxies to cache content. For static assets like css, js, or image files this might be intended, however, the resources should be reviewed to ensure that no sensitive content will be cached.

* URL: https://host.docker.internal:8443/api/health/live
  * Node Name: `https://host.docker.internal:8443/api/health/live`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/ledger/public-keys
  * Node Name: `https://host.docker.internal:8443/api/ledger/public-keys`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://host.docker.internal:8443/api/seal/public-keys
  * Node Name: `https://host.docker.internal:8443/api/seal/public-keys`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``


Instances: 3

### Solution

For secure content, ensure the cache-control HTTP header is set with "no-cache, no-store, must-revalidate". If an asset should be cached consider setting the directives "public, max-age, immutable".

### Reference


* [ https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html#web-content-caching ](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html#web-content-caching)
* [ https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control ](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control)
* [ https://grayduck.mn/2021/09/13/cache-control-recommendations/ ](https://grayduck.mn/2021/09/13/cache-control-recommendations/)


#### CWE Id: [ 525 ](https://cwe.mitre.org/data/definitions/525.html)


#### WASC Id: 13

#### Source ID: 3

### [ Storable and Cacheable Content ](https://www.zaproxy.org/docs/alerts/10049/)



##### Informational (Medium)

### Description

The response contents are storable by caching components such as proxy servers, and may be retrieved directly from the cache, rather than from the origin server by the caching servers, in response to similar requests from other users. If the response data is sensitive, personal or user-specific, this may result in sensitive information being leaked. In some cases, this may even result in a user gaining complete control of the session of another user, depending on the configuration of the caching components in use in their environment. This is primarily an issue where "shared" caching servers such as "proxy" caches are configured on the local network. This configuration is typically found in corporate or educational environments, for instance.

* URL: https://host.docker.internal:8443/api/health
  * Node Name: `https://host.docker.internal:8443/api/health`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: ``
  * Other Info: `In the absence of an explicitly specified caching lifetime directive in the response, a liberal lifetime heuristic of 1 year was assumed. This is permitted by rfc7234.`


Instances: 1

### Solution

Validate that the response does not contain sensitive, personal or user-specific information. If it does, consider the use of the following HTTP response headers, to limit, or prevent the content being stored and retrieved from the cache by another user:
Cache-Control: no-cache, no-store, must-revalidate, private
Pragma: no-cache
Expires: 0
This configuration directs both HTTP 1.0 and HTTP 1.1 compliant caching servers to not store the response, and to not retrieve the response (without validation) from the cache, in response to a similar request.

### Reference


* [ https://datatracker.ietf.org/doc/html/rfc7234 ](https://datatracker.ietf.org/doc/html/rfc7234)
* [ https://datatracker.ietf.org/doc/html/rfc7231 ](https://datatracker.ietf.org/doc/html/rfc7231)
* [ https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html ](https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html)


#### CWE Id: [ 524 ](https://cwe.mitre.org/data/definitions/524.html)


#### WASC Id: 13

#### Source ID: 3


