// DEMO ONLY: intentionally insecure code for security-scan demonstration.
// Opens an external page without rel="noopener", so the new window can access
// window.opener (Sonar S5148, reverse tabnabbing).
function openExternalLink(url) {
  const link = document.createElement("a");
  link.href = url;
  link.target = "_blank";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}
