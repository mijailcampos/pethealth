// Thin wrapper over fetch: throws an Error with the API's message on failure.
async function request(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const d = data.detail
    throw new Error(Array.isArray(d) ? d.map((e) => e.msg).join('; ') : d || res.statusText)
  }
  return data
}

export const api = {
  pets: () => request('GET', '/api/pets'),
  createPet: (pet) => request('POST', '/api/pets', pet),
  medications: (petId) => request('GET', `/api/pets/${petId}/medications`),
  createMedication: (petId, med) => request('POST', `/api/pets/${petId}/medications`, med),
  deactivate: (medId) => request('POST', `/api/medications/${medId}/deactivate`),
  recordDose: (medId, dose) => request('POST', `/api/medications/${medId}/doses`, dose),
  undoDose: (doseId) => request('DELETE', `/api/doses/${doseId}`),
  history: (petId) => request('GET', `/api/pets/${petId}/doses`),
  changeStock: (medId, change) => request('POST', `/api/medications/${medId}/stock`, change),
}
