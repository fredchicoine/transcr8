const VARIABLES = [
	{ variableId: 'state', name: 'État (PRÊT, EN COURS, QUESTIONS, PAUSE, HORS LIGNE)' },
	{ variableId: 'elapsed', name: "Durée de l'enregistrement (hh:mm:ss)" },
	{ variableId: 'speaker', name: 'Intervenant en cours' },
	{ variableId: 'session', name: 'Titre de la session' },
	{ variableId: 'speakers', name: "Nombre d'intervenants" },
	{ variableId: 'level', name: "Niveau d'entrée (dBFS)" },
	{ variableId: 'lag', name: 'Délai de transcription' },
	{ variableId: 'view', name: 'Affichage (ÉPURÉ / VERBATIM)' },
	{ variableId: 'last_message', name: 'Dernier message de Transcr8' },
]
module.exports = { VARIABLES }
