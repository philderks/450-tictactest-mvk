package ch.bbw.m450.tictactoe;

import com.microsoft.playwright.*;
import org.junit.jupiter.api.*;

import java.net.*;
import java.nio.file.Path;
import java.util.*;

import static org.junit.jupiter.api.Assertions.*;

@TestInstance(TestInstance.Lifecycle.PER_CLASS)
abstract class WebTarget {
	protected final String environment = System.getenv("TICTACTEST_ENVIRONMENT");
	protected Playwright playwright;
	protected Page page;
	protected URI base;
	protected final List<String> requests = new ArrayList<>();
	protected final List<String> diagnostics = new ArrayList<>();

	@BeforeAll
	@Timeout(35)
	void openFrontend() {
		assertTrue("staging".equals(environment) || "prod".equals(environment), "Expected staging or prod");
		base = URI.create(Objects.requireNonNull(System.getenv("TICTACTEST_FRONTEND_URL")));
		assertNotNull(base.getHost());
		assertEquals(base.resolve("/"), base, "Use an origin URL ending in /");
		playwright = Playwright.create();
		var options = new BrowserType.LaunchOptions().setTimeout(15000);
		String chrome = System.getenv("CHROME");
		if (chrome == null) options.setChannel("chrome");
		else options.setExecutablePath(Path.of(chrome));
		page = playwright.chromium().launch(options).newPage();
		page.setDefaultTimeout(5000);
		page.onConsoleMessage(message -> diagnostics.add(message.text()));
		page.onPageError(diagnostics::add);
		page.onRequest(request -> requests.add(request.url()));
		// Observe the iframe target but do not start another game JVM.
		page.route("**/*", route -> {
			var request = route.request();
			if (!request.method().equals("GET") || !request.url().startsWith(base.toString())
					|| request.frame() != page.mainFrame()) route.abort();
			else route.resume();
		});
		assertTrue(page.navigate(base.toString()).ok(), "Cannot inspect frontend");
		assertEquals(base.toString(), page.url());
	}

	@AfterAll
	void closeBrowser() {
		if (playwright != null) playwright.close();
	}

}
