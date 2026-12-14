const { combineRgb } = require('@companion-module/base')

const DARK = combineRgb(29, 29, 27)
const WHITE = combineRgb(255, 255, 255)

function button(category, name, text, action, feedbacks, options = {}, size = '14') {
	return {
		type: 'button',
		category,
		name,
		style: { text, size, color: WHITE, bgcolor: DARK },
		steps: [{ down: [{ actionId: action, options }], up: [] }],
		feedbacks: feedbacks.map((f) => ({ feedbackId: f, options: {} })),
	}
}

function getPresets() {
	const C = 'Transcr8'
	const I = 'Transcr8 · infos'
	return {
		rec: button(C, 'Enregistrer / arrêter', '● REC\\n$(transcr8:elapsed)', 'rec_toggle',
			['offline', 'recording', 'stop_armed', 'signal_lost'], {}, '14'),
		rec_start: button(C, 'Démarrer seulement', '● START', 'rec_start', ['offline', 'recording']),
		rec_stop: button(C, 'Arrêter (2 appuis)', '■ STOP', 'rec_stop', ['offline', 'stop_armed'], { confirm: false }),
		questions: button(C, 'Période de questions', 'QUESTIONS', 'questions_toggle', ['offline', 'questions']),
		pause: button(C, 'Pause / reprise', 'PAUSE', 'pause_toggle', ['offline', 'paused']),
		next: button(C, 'Conférencier suivant', 'CONFÉ\\nSUIVANT', 'next_speaker', ['offline']),
		note: button(C, 'Note', 'NOTE\\nDiapo', 'note', ['offline'], { text: 'Diapo' }),
		alarm: button(C, "Couper l'alarme", 'ALARME\\nOFF', 'mute_alarm', ['offline', 'signal_lost']),
		monitor: button(C, 'Écoute casque', 'CASQUE', 'monitor_toggle', ['offline', 'monitor']),
		captions: button(C, 'Sortie sous-titres', 'SOUS-\\nTITRES', 'captions_toggle', ['offline', 'captions']),
		view: button(C, 'Verbatim / épuré', '$(transcr8:view)', 'view_toggle', ['offline', 'verbatim'], {}, '14'),
		state: { ...button(I, 'État', '$(transcr8:state)\\n$(transcr8:elapsed)', 'rec_toggle', ['offline', 'recording', 'questions', 'paused', 'signal_lost'], {}, '14'), steps: [] },
		speaker: { ...button(I, 'Intervenant', '$(transcr8:speaker)', 'rec_toggle', ['offline'], {}, 'auto'), steps: [] },
		level: { ...button(I, 'Niveau', 'NIVEAU\\n$(transcr8:level)', 'rec_toggle', ['offline', 'signal_lost'], {}, '14'), steps: [] },
	}
}
module.exports = { getPresets }
