# The follow-up workflow

![The workflow switched on, with the branch on Lead Status](workflow-on.png)

A HubSpot workflow, "Book an assessment follow-up", is switched on in the portal. It starts when the "Book an assessment" form (the one on the landing page) is submitted, and runs six steps:

1. Edit record: set the contact's Lead Status to In Progress.
2. Create a task, "Call the new assessment request within one business day", type Call, assigned to the contact owner.
3. Send an internal email notification, "New assessment request", to the portal user.
4. Delay one day.
5. Branch on Lead Status. A contact still at In Progress goes on to step 6, anything else ends.
6. Edit record: set Lead Status to Attempted to Contact.

The Workflows write API refused my key (403), so I built it in the workflow editor.

What I ran and what I did not: I enrolled the existing form-made test contact by hand from the workflow's Enroll button. The run log for it shows the property update, the task creation, the internal email and the start of the delay each as Success. The task came out assigned to no one, because that contact has no owner; the owner field is a real setting I have not filled in. The branch and step 6 have not run, because the delay ends on 5 December 2026. I did not see the form trigger itself fire: my automated submissions (the headless problem in the README) made no contact, so there was nothing for the trigger to enrol.
