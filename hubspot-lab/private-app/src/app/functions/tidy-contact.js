// Serverless endpoint function for the clinic lab. It does what the workflow custom code
// action does, but on request: GET /api/tidy-contact?name=  MARIA   santos &phone=0917 555 0147
// returns the cleaned name and a +63 phone number.

function tidyName(raw) {
  return String(raw || "")
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase())
    .join(" ");
}

function tidyPhone(raw) {
  const digits = String(raw || "").replace(/\D/g, "");
  if (digits.startsWith("63") && digits.length === 12) return "+" + digits;
  if (digits.startsWith("0") && digits.length === 11) return "+63" + digits.slice(1);
  return "";
}

exports.main = async (context) => {
  const query = (context && (context.query || context.params)) || {};
  // HubSpot rejects a bare value: an endpoint must return statusCode, body and headers.
  return {
    statusCode: 200,
    body: {
      name: tidyName(query.name),
      phone: tidyPhone(query.phone),
    },
    headers: { "Content-Type": "application/json" },
  };
};
