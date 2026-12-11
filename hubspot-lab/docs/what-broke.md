---
type: reference
updated: 2026-12-12
---

*What went wrong while building and testing the HubSpot lab, with the cause and the check that now catches it. The [README](../README.md) lists them in one line each.*

- **Two uploads were refused for reasons the files do not show.** A group child named `label` ("field name cannot be 'label'") and a field of type `textarea` ("'unknown' is not a valid field type"). `tests/test_theme.py` now fails on each of them offline, together with the silent failure in the next item.
- **The header and footer rendered as nothing, twice, with no error.** First the partials pointed at `../modules/` from `templates/partials/`, which lands in the wrong folder (HubSpot resolves a path from the folder of the file that holds it, and the module folder is `../../modules/`). Then the partials had no `templateType: global_partial` annotation, which `global_partial` needs. The landing template had the same wrong path, written as `../partials/` from `templates/`. All three are checks in the test.
- **A published page keeps its pre rendered HTML.** After a template change the live page still showed the old markup until the page was published again (the response carries an `X-Hs-Prerendered` time). Changing a page's internal name and pressing Update re-rendered it.
- **Headless browser submissions made no contact.** Two form submissions from headless Chromium got a 200 from the submit request and no contact appeared in 8 minutes of polling the CRM search. The same form filled in a real Edge window made the contact in under a minute. I do not know HubSpot's reason, so `scripts/submit_test_form.cjs` prints the submit status code and the README does not claim it creates a contact.
- **Boolean overrides from a template were ignored.** `show_image=false` inside `dnd_module` left the image showing; setting it with `{% module_attribute "show_image" is_json=True %}false{% end_module_attribute %}` worked.
- **The first deployed function answered 500.** It returned a plain object, and HubSpot's reply was `The serverless function returned an invalid response format. The response must be a JSON object containing the supported fields: statusCode (number), body (object), headers (object).` The function now returns those three fields, a test pins the shape, and the second build returns 200. `hs cms upload` also refuses a new serverless function, because HubSpot now takes them only as developer projects.
- **The CLI login had gone stale.** `hs project create` failed with `Couldn't find a refresh token for user` until I made the account auth again with the personal access key from the portal.
