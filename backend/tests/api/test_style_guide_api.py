def test_history_lists_the_saves_newest_first(client, project_slug):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"style_guide": "Narration\n- A."})
    client.patch(url, json={"style_guide": "Narration\n- B."})
    items = client.get(f"{url}/style-guide/history").json()["items"]
    assert [(i["label"], i["current"]) for i in items] == [("Edited Narration", True), ("Edited Narration", False)]


def test_restore_puts_the_old_text_back_as_the_current_version(client, project_slug):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"style_guide": "Narration\n- A."})
    client.patch(url, json={"style_guide": "Narration\n- B."})
    oldest = client.get(f"{url}/style-guide/history").json()["items"][-1]
    res = client.post(f"{url}/style-guide/versions/{oldest['id']}/restore")
    assert res.status_code == 200 and res.json()["style_guide"] == "Narration\n- A."
    assert res.json()["items"][0]["event"] == "restore"
    assert client.get(f"{url}/style-guide/history").json()["style_guide"] == "Narration\n- A."


def test_restore_of_an_unknown_version_is_404(client, project_slug):
    res = client.post(f"/api/projects/{project_slug}/style-guide/versions/999/restore")
    assert (res.status_code, res.json()["detail"]) == (404, "version not found")


def test_restoring_the_current_version_changes_nothing(client, project_slug):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"style_guide": "Narration\n- A."})
    current = client.get(f"{url}/style-guide/history").json()["items"][0]
    res = client.post(f"{url}/style-guide/versions/{current['id']}/restore")
    assert res.status_code == 200 and res.json()["style_guide"] == "Narration\n- A."
    assert len(res.json()["items"]) == 1


def test_history_returns_the_guide_and_the_cut(client, project_slug):
    url = f"/api/projects/{project_slug}/style-guide/history"
    empty = client.get(url).json()
    assert (empty["style_guide"], empty["cut"], empty["items"]) == ("", 10500, [])
    client.patch(f"/api/projects/{project_slug}", json={"style_guide": "Narration\n- A."})
    assert client.get(url).json()["style_guide"] == "Narration\n- A."
