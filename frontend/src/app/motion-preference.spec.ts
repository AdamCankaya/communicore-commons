import { TestBed } from "@angular/core/testing";
import { MotionPickerComponent, MotionPreference } from "./motion-preference";

describe("MotionPreference", () => {
  let matchMediaDescriptor: PropertyDescriptor | undefined;
  let storageDescriptor: PropertyDescriptor | undefined;

  beforeEach(() => {
    matchMediaDescriptor = Object.getOwnPropertyDescriptor(window, "matchMedia");
    storageDescriptor = Object.getOwnPropertyDescriptor(window, "localStorage");
    localStorage.clear();
    TestBed.resetTestingModule();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
    if (matchMediaDescriptor) Object.defineProperty(window, "matchMedia", matchMediaDescriptor);
    else Reflect.deleteProperty(window, "matchMedia");
    if (storageDescriptor) Object.defineProperty(window, "localStorage", storageDescriptor);
    else Reflect.deleteProperty(window, "localStorage");
  });

  it("defaults to System and follows the operating system setting", () => {
    const service = TestBed.inject(MotionPreference);
    expect(service.preference()).toBe("system");
    expect(service.effective()).toBe("full");
  });

  it("uses Off for System when reduced motion is requested and tracks changes", () => {
    let listener: ((event: MediaQueryListEvent) => void) | undefined;
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      value: () => ({
        matches: true,
        addEventListener: (_name: string, callback: (event: MediaQueryListEvent) => void) => {
          listener = callback;
        },
      }),
    });
    const service = TestBed.inject(MotionPreference);
    expect(service.effective()).toBe("off");
    listener?.({ matches: false } as MediaQueryListEvent);
    expect(service.effective()).toBe("full");
  });

  it("lets explicit choices override the system setting and persists them", () => {
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      value: () => ({ matches: true, addEventListener: () => undefined }),
    });
    const service = TestBed.inject(MotionPreference);
    service.set("subtle");
    expect(service.effective()).toBe("subtle");
    expect(localStorage.getItem("communicore.motion-preference.v1")).toBe("subtle");
    TestBed.resetTestingModule();
    expect(TestBed.inject(MotionPreference).preference()).toBe("subtle");
  });

  it("falls back to System for invalid saved values and unavailable storage", () => {
    localStorage.setItem("communicore.motion-preference.v1", "wild");
    expect(TestBed.inject(MotionPreference).preference()).toBe("system");
    TestBed.resetTestingModule();
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      get: () => { throw new Error("blocked"); },
    });
    const service = TestBed.inject(MotionPreference);
    expect(service.preference()).toBe("system");
    service.set("off");
    expect(service.effective()).toBe("off");
  });
});

describe("MotionPickerComponent", () => {
  it("provides an accessible selector for all four settings", () => {
    const fixture = TestBed.createComponent(MotionPickerComponent);
    fixture.detectChanges();
    const select = fixture.nativeElement.querySelector("select") as HTMLSelectElement;
    expect(select.getAttribute("aria-label")).toBe("Motion preference");
    expect(Array.from(select.options).map(option => option.value)).toEqual(["system", "full", "subtle", "off"]);
    select.value = "off";
    select.dispatchEvent(new Event("change"));
    expect(fixture.componentInstance.motion.preference()).toBe("off");
  });
});
