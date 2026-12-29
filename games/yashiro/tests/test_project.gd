extends GutTest

func test_content_and_api_singletons_exist() -> void:
	for name in ["Api", "Connect", "Session", "Shop", "SaveGame", "Content", "Assets"]:
		assert_not_null(get_node_or_null("/root/" + name), name)
