// Module Bitfocus Companion pour Transcr8 (Captiv8).
// Parle à l'API HTTP locale de Transcr8 (menu Télécommande → Stream Deck / Companion).
const { InstanceBase, InstanceStatus, Regex, runEntrypoint } = require('@companion-module/base')
const { getActions } = require('./actions')
const { getFeedbacks } = require('./feedbacks')
const { getPresets } = require('./presets')
const { VARIABLES } = require('./variables')

class Transcr8Instance extends InstanceBase {
	constructor(internal) {
		super(internal)
		this.state = {}
		this.timer = null
		this.lastMessage = ''
		this.failures = 0
	}

	async init(config) {
		this.config = config
		this.setActionDefinitions(getActions(this))
		this.setFeedbackDefinitions(getFeedbacks(this))
		this.setPresetDefinitions(getPresets())
		this.setVariableDefinitions(VARIABLES)
		this.startPolling()
	}

	async destroy() {
		this.stopPolling()
	}

	async configUpdated(config) {
		this.config = config
		this.state = {}
		this.startPolling()
	}

	getConfigFields() {
		return [
			{
				type: 'static-text',
				id: 'info',
				width: 12,
				label: 'Transcr8',
				value:
					'Dans Transcr8 : menu Télécommande → Stream Deck / Companion. ' +
					'Sur le même Mac : 127.0.0.1, sans jeton. Sur un autre ordinateur : IP du Mac et jeton.',
			},
			{ type: 'textinput', id: 'host', label: 'Hôte', width: 6, default: '127.0.0.1', regex: Regex.HOSTNAME },
			{ type: 'number', id: 'port', label: 'Port', width: 3, default: 8765, min: 1, max: 65535 },
			{ type: 'number', id: 'poll', label: 'Rafraîchissement (ms)', width: 3, default: 500, min: 200, max: 5000 },
			{ type: 'textinput', id: 'token', label: 'Jeton (accès réseau seulement)', width: 12, default: '' },
		]
	}

	url(path) {
		const host = (this.config.host || '127.0.0.1').trim()
		return `http://${host}:${this.config.port || 8765}/api${path}`
	}

	async request(path, method = 'GET', body = undefined) {
		const headers = { 'Content-Type': 'application/json' }
		if (this.config.token) headers['X-Transcr8-Token'] = this.config.token
		const res = await fetch(this.url(path), {
			method,
			headers,
			body: body === undefined ? undefined : JSON.stringify(body),
			signal: AbortSignal.timeout(4000),
		})
		const data = await res.json().catch(() => ({}))
		if (res.status === 401) throw new Error('Jeton refusé par Transcr8')
		if (!res.ok && !('ok' in data)) throw new Error(`HTTP ${res.status}`)
		return data
	}

	async action(name, params = {}) {
		try {
			const r = await this.request(`/action/${encodeURIComponent(name)}`, 'POST', params)
			this.lastMessage = r.message || ''
			if (r.ok === false) this.log('warn', `${name} : ${r.message || 'refusé'}`)
		} catch (e) {
			this.lastMessage = String(e.message || e)
			this.log('error', `${name} : ${this.lastMessage}`)
		}
		this.setVariableValues({ last_message: this.lastMessage })
		this.poll() // retour visuel immédiat
	}

	startPolling() {
		this.stopPolling()
		this.updateStatus(InstanceStatus.Connecting)
		this.poll()
		this.timer = setInterval(() => this.poll(), Math.max(200, Number(this.config.poll) || 500))
	}

	stopPolling() {
		if (this.timer) clearInterval(this.timer)
		this.timer = null
	}

	async poll() {
		if (this.polling) return
		this.polling = true
		try {
			const s = await this.request('/status')
			this.failures = 0
			this.state = { ...s, connected: true }
			this.updateStatus(s.ready === false ? InstanceStatus.UnknownWarning : InstanceStatus.Ok,
				s.ready === false ? 'Modèles en chargement' : null)
		} catch (e) {
			this.failures++
			if (this.failures >= 2 || !this.state.connected) {
				this.state = { connected: false }
				this.updateStatus(InstanceStatus.ConnectionFailure, String(e.message || e))
			}
		} finally {
			this.polling = false
		}
		this.publish()
	}

	publish() {
		const s = this.state
		let state = 'HORS LIGNE'
		if (s.connected) {
			if (s.stopping) state = 'ARRÊT…'
			else if (s.recording && s.paused) state = 'PAUSE'
			else if (s.recording && s.questions) state = 'QUESTIONS'
			else if (s.recording) state = 'EN COURS'
			else state = 'PRÊT'
		}
		this.setVariableValues({
			state,
			elapsed: s.elapsed_tc ? s.elapsed_tc.slice(0, 8) : '--:--:--',
			speaker: s.speaker || '',
			session: s.session || '',
			speakers: s.speakers ?? 0,
			level: s.level_dbfs !== undefined ? `${Math.round(s.level_dbfs)} dB` : '',
			lag: s.lag !== undefined ? `${s.lag} s` : '',
			view: s.view === 'verbatim' ? 'VERBATIM' : 'ÉPURÉ',
			last_message: this.lastMessage,
		})
		this.checkFeedbacks()
	}
}

runEntrypoint(Transcr8Instance, [])
