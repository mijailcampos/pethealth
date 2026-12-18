<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from './api.js'

const pets = ref([])
const petId = ref(null)
const meds = ref([])
const history = ref([])
const error = ref('')
const newPetName = ref('')
const showMedForm = ref(false)
const medForm = ref(blankMed())
const stockInput = ref({}) // medId -> number typed in the stock box

function blankMed() {
  return { name: '', strength: '', pills_per_dose: 1, times: '08:00,20:00', stock: 30,
           needs_prescription: false, end_date: '' }
}

const pet = computed(() => pets.value.find((p) => p.id === petId.value))

const fmt = (iso) =>
  iso ? new Date(iso).toLocaleString('en-GB', { weekday: 'short', day: 'numeric',
        month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'
const pills = (n) => `${+n.toFixed(2)} pill${n === 1 ? '' : 's'}`
const statusLabel = { taken: 'Taken', spat_out: 'Spat out', skipped: 'Skipped' }

async function run(fn) {
  error.value = ''
  try { await fn() } catch (e) { error.value = e.message }
}

async function loadPets() {
  pets.value = await api.pets()
  if (!petId.value && pets.value.length) petId.value = pets.value[0].id
  await loadPet()
}

async function loadPet() {
  if (!petId.value) return
  ;[meds.value, history.value] = await Promise.all([api.medications(petId.value),
                                                     api.history(petId.value)])
}

const addPet = () => run(async () => {
  const p = await api.createPet({ name: newPetName.value.trim() })
  newPetName.value = ''
  petId.value = p.id
  await loadPets()
})

const addMed = () => run(async () => {
  const body = { ...medForm.value, end_date: medForm.value.end_date || null }
  await api.createMedication(petId.value, body)
  medForm.value = blankMed()
  showMedForm.value = false
  await loadPet()
})

const mark = (med, slot, status) => run(async () => {
  await api.recordDose(med.id, { scheduled_for: slot, status })
  await loadPet()
})

const undo = (dose) => run(async () => {
  await api.undoDose(dose.id)
  await loadPet()
})

const stock = (med, kind) => run(async () => {
  const n = Number(stockInput.value[med.id])
  if (!(n >= 0)) throw new Error('Type a number of pills first')
  await api.changeStock(med.id, { kind, pills: n })
  stockInput.value[med.id] = ''
  await loadPet()
})

const stop = (med) => run(async () => {
  await api.deactivate(med.id)
  await loadPet()
})

// The next dose can be marked up to 2 hours early (same rule as the API).
const canMarkNext = (med) =>
  med.next_dose && new Date(med.next_dose) - Date.now() <= 2 * 3600 * 1000

const runOutClass = (med) => {
  const d = med.forecast.days_left
  if (d === null) return 'ok'
  return d <= 2 ? 'danger' : d <= 7 ? 'warn' : 'ok'
}

onMounted(() => run(loadPets))
</script>

<template>
  <header>
    <h1>PetHealth</h1>
    <div class="pets">
      <select v-if="pets.length" v-model="petId" @change="run(loadPet)">
        <option v-for="p in pets" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
      <form @submit.prevent="addPet">
        <input v-model="newPetName" placeholder="New pet name" required />
        <button>Add pet</button>
      </form>
    </div>
  </header>

  <p v-if="error" class="error" role="alert">{{ error }}</p>

  <main v-if="pet">
    <section class="meds">
      <div class="section-head">
        <h2>{{ pet.name }}'s medications</h2>
        <button @click="showMedForm = !showMedForm">{{ showMedForm ? 'Cancel' : 'Add medication' }}</button>
      </div>

      <form v-if="showMedForm" class="card med-form" @submit.prevent="addMed">
        <label>Name <input v-model="medForm.name" required /></label>
        <label>Strength <input v-model="medForm.strength" placeholder="e.g. 100 mg" /></label>
        <label>Pills per dose <input v-model.number="medForm.pills_per_dose" type="number" step="0.25" min="0.25" required /></label>
        <label>Times (HH:MM, comma separated) <input v-model="medForm.times" required /></label>
        <label>Pills in the box now <input v-model.number="medForm.stock" type="number" step="0.25" min="0" required /></label>
        <label>Ends on (empty = chronic) <input v-model="medForm.end_date" type="date" /></label>
        <label class="check"><input v-model="medForm.needs_prescription" type="checkbox" /> Needs prescription</label>
        <button>Save medication</button>
      </form>

      <p v-if="!meds.length" class="muted">No medications yet.</p>

      <article v-for="med in meds" :key="med.id" class="card">
        <div class="med-head">
          <h3>{{ med.name }} <small>{{ med.strength }}</small></h3>
          <span v-if="med.needs_prescription" class="badge">Rx</span>
          <span v-if="med.end_date" class="badge temp">until {{ med.end_date }}</span>
        </div>
        <p class="muted">{{ pills(med.pills_per_dose) }} at {{ med.times.split(',').join(', ') }}</p>

        <div v-for="slot in med.due" :key="slot" class="dose due">
          <span>Due: <strong>{{ fmt(slot) }}</strong></span>
          <span class="actions">
            <button class="primary" @click="mark(med, slot, 'taken')">Taken</button>
            <button @click="mark(med, slot, 'spat_out')">Spat out</button>
            <button @click="mark(med, slot, 'skipped')">Skipped</button>
          </span>
        </div>
        <div v-if="med.next_dose" class="dose">
          <span>Next: <strong>{{ fmt(med.next_dose) }}</strong></span>
          <span v-if="canMarkNext(med)" class="actions">
            <button class="primary" @click="mark(med, med.next_dose, 'taken')">Taken</button>
          </span>
        </div>

        <div class="stock" :class="runOutClass(med)">
          <span><strong>{{ pills(med.stock) }}</strong> left · {{ med.forecast.doses_left }} doses</span>
          <span v-if="med.forecast.first_uncovered_dose">
            runs out before {{ fmt(med.forecast.first_uncovered_dose) }}
            ({{ med.forecast.days_left }} days)
          </span>
          <span v-else>enough until the treatment ends</span>
        </div>

        <div class="stock-edit">
          <input v-model="stockInput[med.id]" type="number" step="0.25" min="0" placeholder="pills" />
          <button @click="stock(med, 'restock')">Add new box</button>
          <button @click="stock(med, 'correction')">Set counted pills</button>
          <button class="link" @click="stop(med)">Stop medication</button>
        </div>
      </article>
    </section>

    <section class="history">
      <h2>History</h2>
      <p v-if="!history.length" class="muted">No doses recorded yet.</p>
      <ul>
        <li v-for="d in history" :key="d.id">
          <span class="when">{{ fmt(d.scheduled_for) }}</span>
          <span>{{ d.medication_name }}</span>
          <span class="status" :class="d.status">{{ statusLabel[d.status] }}</span>
          <button class="link" @click="undo(d)">Undo</button>
        </li>
      </ul>
    </section>
  </main>

  <p v-else-if="!pets.length" class="muted center">Add a pet to start.</p>
</template>
