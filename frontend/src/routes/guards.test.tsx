import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { useRequireAuthAction } from "@/routes/useRequireAuthAction";
import { loginPath, safeNext } from "@/routes/returnTo";
import { asGuest, asUser, mockApi, renderApp } from "@/test/utils";

const MEMBER_PAGES = [
  "/dashboard",
  "/offers",
  "/orders",
  "/sell",
  "/sell/123/edit",
  "/transport/requests",
  "/transport/profile",
];
const PUBLIC_PAGES = ["/", "/listing/123", "/transport", "/market-prices", "/procurement"];

describe("RequireAuth", () => {
  it.each(MEMBER_PAGES)("sends guests from %s to login with a return URL", async (path) => {
    mockApi(asGuest);
    const { router } = renderApp(path);
    await screen.findByRole("heading", { name: "Ku soo dhawoow mar kale" });
    expect(router.state.location.pathname).toBe("/login");
    expect(new URLSearchParams(router.state.location.search).get("next")).toBe(path);
  });

  it("lets members in, keeping the query string", async () => {
    mockApi(asUser());
    const { router } = renderApp("/orders?id=42");
    await screen.findByRole("heading", { name: "Dalabyo" });
    expect(router.state.location.search).toBe("?id=42");
  });

  it.each(PUBLIC_PAGES)("leaves %s open to guests", async (path) => {
    mockApi(asGuest);
    const { router } = renderApp(path);
    await screen.findByRole("link", { name: "Gal" }); // the session check has finished
    expect(router.state.location.pathname).toBe(path);
  });
});

describe("RequireAdmin", () => {
  it.each([
    ["guests", asGuest],
    ["members", asUser()],
  ])("shows %s a 403 page", async (_, handlers) => {
    mockApi(handlers);
    const { router } = renderApp("/admin");
    await screen.findByRole("heading", { name: "Maamulayaasha oo keliya" });
    expect(screen.getByText("403")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin");
  });

  it("shows the 403 page in English too", async () => {
    localStorage.setItem("xm-lang", "en");
    mockApi(asUser());
    renderApp("/admin");
    await screen.findByRole("heading", { name: "Admins only" });
  });

  it("lets admins in", async () => {
    mockApi(asUser({ role: "admin" }));
    renderApp("/admin");
    await screen.findByRole("heading", { name: "Maamul" });
  });
});

describe("useRequireAuthAction", () => {
  const action = vi.fn<() => void>();
  function Probe() {
    const requireAuth = useRequireAuthAction();
    return (
      <button
        onClick={requireAuth(() => {
          action();
        })}
      >
        offer
      </button>
    );
  }
  const probeRoutes = [
    { path: "/listing/:id", element: <Probe /> },
    { path: "/login", element: <p>login page</p> },
  ];

  beforeEach(() => action.mockReset());

  it("sends guests to login and back, without running the action", async () => {
    mockApi(asGuest);
    const { router } = renderApp("/listing/7?from=search", probeRoutes);
    await waitFor(async () => {
      await userEvent.click(screen.getByRole("button", { name: "offer" }));
      expect(router.state.location.pathname).toBe("/login");
    });
    expect(router.state.location.search).toBe(
      `?next=${encodeURIComponent("/listing/7?from=search")}`,
    );
    expect(action).not.toHaveBeenCalled();
  });

  it("runs the action for members", async () => {
    mockApi(asUser());
    const { router } = renderApp("/listing/7", probeRoutes);
    await waitFor(async () => {
      await userEvent.click(screen.getByRole("button", { name: "offer" }));
      expect(action).toHaveBeenCalled();
    });
    expect(router.state.location.pathname).toBe("/listing/7");
  });
});

describe("return URLs", () => {
  it("only follows paths on this site", () => {
    expect(safeNext("/orders?id=1")).toBe("/orders?id=1");
    for (const bad of [null, "", "https://evil.example", "//evil.example", "/\\evil.example"]) {
      expect(safeNext(bad)).toBe("/");
    }
    expect(safeNext("/login?next=/login")).toBe("/"); // no loops
  });

  it("omits the return URL for the home page", () => {
    expect(loginPath({ pathname: "/" })).toBe("/login");
  });
});
