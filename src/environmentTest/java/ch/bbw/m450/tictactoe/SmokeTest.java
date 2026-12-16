package ch.bbw.m450.tictactoe;

import com.microsoft.playwright.options.RequestOptions;
import org.junit.jupiter.api.*;

import static org.junit.jupiter.api.Assertions.*;

@Timeout(15)
class SmokeTest extends WebTarget {
	@Test
	@DisplayName("TZ-S01: Die Web-Konsole ist erreichbar")
	void webConsole() {
		var response = page.request().get(base.resolve("/console/").toString(), RequestOptions.create().setTimeout(5000).setMaxRedirects(0));
		assertEquals(200, response.status());
		assertTrue(response.headers().get("content-type").contains("text/html"));
	}

	@Test
	@DisplayName("TZ-S02: Das Frontend zeigt beide tatsächlich ausgelieferten Versionen")
	void visibleVersions() {
		checkVersion("frontend", "/version.txt", System.getenv("EXPECTED_FRONTEND"));
		checkVersion("backend", "/backend-version.txt", System.getenv("EXPECTED_BACKEND"));
	}

	private void checkVersion(String component, String path, String expected) {
		assertNotNull(expected, "Expected version missing: " + component);
		var response = page.request().get(base.resolve(path).toString(), RequestOptions.create().setTimeout(5000).setMaxRedirects(0));
		assertEquals(200, response.status());
		assertEquals(expected, response.text().strip());
		var label = page.locator("#" + component + "-version");
		label.waitFor();
		com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat(label).hasText(expected);
	}
}
