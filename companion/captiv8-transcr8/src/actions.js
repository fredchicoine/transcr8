const simple = (self, id, name) => ({
	name,
	options: [],
	callback: () => self.action(id),
})

function getActions(self) {
	return {
		rec_start: simple(self, 'rec_start', "Démarrer l'enregistrement"),
		rec_stop: {
			name: "Arrêter l'enregistrement",
			options: [
				{
					type: 'checkbox',
					id: 'confirm',
					label: 'Arrêter dès le 1er appui (sinon : 2 appuis en 3 s)',
					default: false,
				},
			],
			callback: (a) => self.action('rec_stop', a.options.confirm ? { confirm: true } : {}),
		},
		rec_toggle: simple(self, 'rec_toggle', 'Enregistrer / arrêter (arrêt : 2 appuis en 3 s)'),
		questions_toggle: simple(self, 'questions_toggle', 'Période de questions : début / fin'),
		questions_start: simple(self, 'questions_start', 'Début période de questions'),
		questions_end: simple(self, 'questions_end', 'Fin période de questions'),
		pause_toggle: simple(self, 'pause_toggle', 'Pause / reprise'),
		pause: simple(self, 'pause', 'Pause'),
		resume: simple(self, 'resume', 'Reprise'),
		next_speaker: simple(self, 'next_speaker', 'Conférencier suivant'),
		note: {
			name: 'Insérer une note',
			options: [{ type: 'textinput', id: 'text', label: 'Texte', default: 'Diapo', useVariables: true }],
			callback: async (a, ctx) => {
				const text = await ctx.parseVariablesInString(a.options.text || '')
				return self.action('note', { text })
			},
		},
		mute_alarm: simple(self, 'mute_alarm', "Couper l'alarme de perte de signal"),
		monitor_toggle: simple(self, 'monitor_toggle', 'Écoute casque : on / off'),
		view_toggle: simple(self, 'view_toggle', 'Affichage verbatim / épuré'),
		captions_toggle: simple(self, 'captions_toggle', 'Sortie sous-titres (2e écran) : on / off'),
		captions_on: simple(self, 'captions_on', 'Sortie sous-titres : démarrer'),
		captions_off: simple(self, 'captions_off', 'Sortie sous-titres : arrêter'),
	}
}
module.exports = { getActions }
