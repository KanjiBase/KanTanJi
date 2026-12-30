class_name ErrorText extends RefCounted
## A sentence for the player from an api/ error ({"error": status, "detail": …}).


static func describe(error: Dictionary) -> String:
	if error.is_empty():
		return TranslationServer.translate("err.generic")
	match int(error.get("error", -1)):
		ApiTransport.NETWORK_ERROR:
			return TranslationServer.translate("err.network")
		401:
			return TranslationServer.translate("err.unauthorized")
		403:
			return TranslationServer.translate("err.forbidden")
		409:
			return TranslationServer.translate("err.conflict")
		429:
			return TranslationServer.translate("err.too_many")
	return TranslationServer.translate("err.generic")
