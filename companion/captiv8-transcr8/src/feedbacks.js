const { combineRgb } = require('@companion-module/base')

const RED = combineRgb(255, 0, 0)
const WHITE = combineRgb(255, 255, 255)
const BLACK = combineRgb(0, 0, 0)

const flag = (self, name, description, style, test) => ({
	type: 'boolean',
	name,
	description,
	defaultStyle: style,
	options: [],
	callback: () => Boolean(test(self.state || {})),
})

function getFeedbacks(self) {
	return {
		recording: flag(self, 'Enregistrement en cours', 'Rouge pendant l’enregistrement',
			{ bgcolor: RED, color: WHITE }, (s) => s.recording),
		stop_armed: flag(self, 'Arrêt à confirmer', 'Orange pendant les 3 s où un 2e appui arrête',
			{ bgcolor: combineRgb(255, 140, 0), color: BLACK, text: 'CONFIRMER\\nARRÊT ?' }, (s) => s.stop_armed),
		questions: flag(self, 'Période de questions active', 'Jaune pendant la période de questions',
			{ bgcolor: combineRgb(255, 204, 0), color: BLACK }, (s) => s.questions),
		paused: flag(self, 'En pause', 'Bleu pendant une pause',
			{ bgcolor: combineRgb(0, 102, 204), color: WHITE }, (s) => s.paused),
		signal_lost: flag(self, 'Perte de signal', 'Aucun son ne provient de la console',
			{ bgcolor: RED, color: WHITE, text: 'PERTE\\nSIGNAL' }, (s) => s.signal_lost),
		monitor: flag(self, 'Écoute casque active', '', { bgcolor: combineRgb(0, 140, 60), color: WHITE },
			(s) => s.monitor),
		captions: flag(self, 'Sortie sous-titres active', '', { bgcolor: combineRgb(0, 90, 180), color: WHITE },
			(s) => s.captions_out),
		verbatim: flag(self, 'Affichage verbatim', '', { bgcolor: combineRgb(90, 90, 90), color: WHITE },
			(s) => s.view === 'verbatim'),
		offline: flag(self, 'Transcr8 injoignable', 'Gris foncé si Transcr8 ne répond pas',
			{ bgcolor: combineRgb(40, 40, 40), color: combineRgb(120, 120, 120) }, (s) => !s.connected),
		not_ready: flag(self, 'Modèles en chargement', '', { color: combineRgb(150, 150, 150) },
			(s) => s.connected && s.ready === false),
	}
}
module.exports = { getFeedbacks }
