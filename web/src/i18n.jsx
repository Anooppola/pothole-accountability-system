// English / Kannada strings. Kannada is a first draft - please have a native speaker check it.
import { createContext, useContext, useEffect, useState } from "react";

const S = {
  en: {
    app: "RoadWatch", tagline1: "Report potholes.", tagline2: "Track every repair.",
    portal: "Bengaluru road accountability portal", university: "Dayananda Sagar University · CSE (Data Science)",
    citizen: "Citizen", staff: "BBMP Staff", mobile: "Mobile number", sendOtp: "Send OTP", otp: "OTP",
    yourName: "Your name", verify: "Verify & continue", otpNote: "No password needed. We only use your number to update you on your complaints.",
    demoOtp: "Demo mode – no SMS is sent. Your OTP is", changeNumber: "Change number",
    employeeId: "Employee ID", password: "Password", signIn: "Sign in", signOut: "Sign out",
    hello: "Namaskara,", reportPothole: "Report a pothole", reportSub: "Take a photo – location is added automatically",
    gpsOn: "GPS on", gpsOff: "Location not available – allow location access", gpsWait: "Finding your location…",
    myComplaints: "My complaints", noComplaints: "No complaints yet. Spotted a pothole? Report it.",
    home: "Home", report: "Report", photo: "Photo or video of the pothole", severity: "How bad is it?",
    locationLabel: "Landmark (optional)", submit: "Submit complaint", submitting: "Submitting…",
    submitted: "Complaint registered", duplicateMsg: "This pothole was already reported. We added your report to it, so it gets higher priority.",
    back: "Back", timeline: "Timeline", isFixed: "Is it fixed?", contractorSays: "The contractor says this pothole is repaired. Is it?",
    yesFixed: "Yes, it's fixed", noReopen: "No, reopen", whyNot: "What is still wrong? (optional)",
    yourPhoto: "Your photo", repairPhoto: "Repair photo", thanks: "Thank you for your feedback.",
    "step.1": "Registered", "step.2": "Assigned", "step.3": "Repaired", "step.4": "Verified",
    Minor: "Minor", Moderate: "Moderate", Critical: "Critical",
    dashboard: "Dashboard", map: "Map", complaints: "Complaints", aiDetections: "AI detections",
    reinspection: "Re-inspection", videos: "Survey videos", jobs: "My jobs", signedInAs: "Signed in as",
    openPotholes: "Open potholes", openSub: "from video + citizen reports", p1: "P1 Urgent", p1Sub: "in driving path or critical",
    verifiedFixed: "Verified repaired", verifiedSub: "confirmed by re-survey", failed: "Failed repairs", failedSub: "still found after repair",
    potholeMap: "Pothole map", priorityQueue: "Priority queue", repairVerification: "Repair verification",
    noFailed: "No failed repairs found yet. Run a re-inspection after repairs.", reports: "citizen reports",
    uploadVideo: "Upload survey video", videoFile: "Road video (MP4 / MOV)", gpsFile: "GPS track (.gpx or .csv, optional)",
    gpsOffset: "GPS offset (s)", upload: "Upload & analyse", uploading: "Uploading…", queued: "Uploaded. Analysis runs in the background – refresh in a minute.",
    status: "Status", potholes: "Potholes", duration: "Duration", uploaded: "Uploaded", refresh: "Refresh",
    approve: "Approve", reject: "Reject", pending: "Pending", approved: "Approved", rejected: "Rejected", all: "All",
    confidence: "confidence", frames: "frames", inPath: "in path", authority: "Authority",
    assign: "Assign", contractor: "Contractor", dueDate: "Due date", save: "Save", notes: "Notes",
    reportRepair: "Report repair done", afterPhoto: "After-repair photo", description: "What was done",
    beforeVideo: "Before drive", afterVideo: "After drive (same road, after repairs)", runCheck: "Run re-inspection",
    Repaired: "Repaired", "Not repaired": "Not repaired", "Patched badly": "Patched badly", "Not inspected": "Not inspected",
    before: "Before", after: "After", nothing: "Nothing here yet.", loading: "Loading…", location: "Location",
    citizenReports: "Citizen reports", id: "ID",
    latitude: "Latitude", longitude: "Longitude", retryGps: "Try GPS again", tapMap: "Tap the map where the pothole is, or type the coordinates.",
    gpsDenied: "Location access is blocked for this site", gpsHelp: "Allow location in the browser (lock icon next to the address) and, on a Mac, in System Settings > Privacy & Security > Location Services. Or tap the map below.",
    locSet: "Location set", locFromFile: "No location yet – we will try the location saved in your photo/video.",
    staffNote: "Staff accounts are created by the BBMP admin – there is no self sign-up. Citizens: use the Citizen tab.",
    showPassword: "Show password", hidePassword: "Hide password",
    account: "Account menu", myProfile: "My profile", profile: "Profile", personalDetails: "Personal details",
    fullName: "Full name", email: "Email", area: "Area / locality", optional: "optional", saveChanges: "Save changes",
    saved: "Profile saved.", memberSince: "Member since", preferences: "Preferences", language: "Language",
    change: "Change", newNumber: "New mobile number", cancel: "Cancel", otpSentTo: "OTP sent to", phoneChanged: "Mobile number updated.",
    needFile: "Please add a photo or video of the pothole.", badCoords: "Latitude must be -90 to 90 and longitude -180 to 180.",
  },
  kn: {
    app: "RoadWatch", tagline1: "ಗುಂಡಿಗಳನ್ನು ವರದಿ ಮಾಡಿ.", tagline2: "ಪ್ರತಿ ದುರಸ್ತಿಯನ್ನು ಗಮನಿಸಿ.",
    portal: "ಬೆಂಗಳೂರು ರಸ್ತೆ ಹೊಣೆಗಾರಿಕೆ ಪೋರ್ಟಲ್", university: "ದಯಾನಂದ ಸಾಗರ ವಿಶ್ವವಿದ್ಯಾಲಯ · CSE (ಡೇಟಾ ಸೈನ್ಸ್)",
    citizen: "ನಾಗರಿಕ", staff: "ಬಿಬಿಎಂಪಿ ಸಿಬ್ಬಂದಿ", mobile: "ಮೊಬೈಲ್ ಸಂಖ್ಯೆ", sendOtp: "OTP ಕಳುಹಿಸಿ", otp: "OTP",
    yourName: "ನಿಮ್ಮ ಹೆಸರು", verify: "ಪರಿಶೀಲಿಸಿ ಮುಂದುವರಿಯಿರಿ", otpNote: "ಪಾಸ್‌ವರ್ಡ್ ಬೇಕಿಲ್ಲ. ನಿಮ್ಮ ದೂರುಗಳ ಬಗ್ಗೆ ತಿಳಿಸಲು ಮಾತ್ರ ನಿಮ್ಮ ಸಂಖ್ಯೆಯನ್ನು ಬಳಸುತ್ತೇವೆ.",
    demoOtp: "ಡೆಮೊ ಮೋಡ್ – SMS ಕಳುಹಿಸಲಾಗುವುದಿಲ್ಲ. ನಿಮ್ಮ OTP", changeNumber: "ಸಂಖ್ಯೆ ಬದಲಿಸಿ",
    employeeId: "ನೌಕರರ ಐಡಿ", password: "ಪಾಸ್‌ವರ್ಡ್", signIn: "ಸೈನ್ ಇನ್", signOut: "ಸೈನ್ ಔಟ್",
    hello: "ನಮಸ್ಕಾರ,", reportPothole: "ಗುಂಡಿ ವರದಿ ಮಾಡಿ", reportSub: "ಫೋಟೋ ತೆಗೆಯಿರಿ – ಸ್ಥಳ ತಾನಾಗಿಯೇ ಸೇರುತ್ತದೆ",
    gpsOn: "GPS ಆನ್", gpsOff: "ಸ್ಥಳ ಲಭ್ಯವಿಲ್ಲ – ಸ್ಥಳ ಅನುಮತಿ ನೀಡಿ", gpsWait: "ನಿಮ್ಮ ಸ್ಥಳ ಹುಡುಕಲಾಗುತ್ತಿದೆ…",
    myComplaints: "ನನ್ನ ದೂರುಗಳು", noComplaints: "ಇನ್ನೂ ದೂರುಗಳಿಲ್ಲ. ಗುಂಡಿ ಕಂಡರೆ ವರದಿ ಮಾಡಿ.",
    home: "ಮುಖಪುಟ", report: "ವರದಿ", photo: "ಗುಂಡಿಯ ಫೋಟೋ ಅಥವಾ ವಿಡಿಯೋ", severity: "ಎಷ್ಟು ಗಂಭೀರ?",
    locationLabel: "ಹೆಗ್ಗುರುತು (ಐಚ್ಛಿಕ)", submit: "ದೂರು ಸಲ್ಲಿಸಿ", submitting: "ಸಲ್ಲಿಸಲಾಗುತ್ತಿದೆ…",
    submitted: "ದೂರು ದಾಖಲಾಗಿದೆ", duplicateMsg: "ಈ ಗುಂಡಿಯನ್ನು ಈಗಾಗಲೇ ವರದಿ ಮಾಡಲಾಗಿದೆ. ನಿಮ್ಮ ವರದಿಯನ್ನು ಸೇರಿಸಲಾಗಿದೆ, ಇದರಿಂದ ಆದ್ಯತೆ ಹೆಚ್ಚುತ್ತದೆ.",
    back: "ಹಿಂದೆ", timeline: "ಕಾಲಾನುಕ್ರಮ", isFixed: "ಸರಿಯಾಗಿದೆಯೇ?", contractorSays: "ಈ ಗುಂಡಿ ದುರಸ್ತಿಯಾಗಿದೆ ಎಂದು ಗುತ್ತಿಗೆದಾರರು ಹೇಳುತ್ತಾರೆ. ನಿಜವೇ?",
    yesFixed: "ಹೌದು, ಸರಿಯಾಗಿದೆ", noReopen: "ಇಲ್ಲ, ಮತ್ತೆ ತೆರೆಯಿರಿ", whyNot: "ಇನ್ನೂ ಏನು ತಪ್ಪಾಗಿದೆ? (ಐಚ್ಛಿಕ)",
    yourPhoto: "ನಿಮ್ಮ ಫೋಟೋ", repairPhoto: "ದುರಸ್ತಿ ಫೋಟೋ", thanks: "ನಿಮ್ಮ ಪ್ರತಿಕ್ರಿಯೆಗೆ ಧನ್ಯವಾದಗಳು.",
    "step.1": "ದಾಖಲಾಗಿದೆ", "step.2": "ನಿಯೋಜಿಸಲಾಗಿದೆ", "step.3": "ದುರಸ್ತಿಯಾಗಿದೆ", "step.4": "ಪರಿಶೀಲಿಸಲಾಗಿದೆ",
    Minor: "ಸಣ್ಣ", Moderate: "ಮಧ್ಯಮ", Critical: "ಗಂಭೀರ",
    dashboard: "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", map: "ನಕ್ಷೆ", complaints: "ದೂರುಗಳು", aiDetections: "AI ಪತ್ತೆಗಳು",
    reinspection: "ಮರುಪರಿಶೀಲನೆ", videos: "ಸಮೀಕ್ಷಾ ವಿಡಿಯೋಗಳು", jobs: "ನನ್ನ ಕೆಲಸಗಳು", signedInAs: "ಸೈನ್ ಇನ್ ಆದವರು",
    openPotholes: "ತೆರೆದ ಗುಂಡಿಗಳು", openSub: "ವಿಡಿಯೋ + ನಾಗರಿಕ ವರದಿಗಳಿಂದ", p1: "P1 ತುರ್ತು", p1Sub: "ಚಾಲನಾ ಮಾರ್ಗದಲ್ಲಿ ಅಥವಾ ಗಂಭೀರ",
    verifiedFixed: "ದೃಢಪಡಿಸಿದ ದುರಸ್ತಿ", verifiedSub: "ಮರು-ಸಮೀಕ್ಷೆಯಿಂದ ದೃಢ", failed: "ವಿಫಲ ದುರಸ್ತಿಗಳು", failedSub: "ದುರಸ್ತಿ ನಂತರವೂ ಕಂಡುಬಂದಿದೆ",
    potholeMap: "ಗುಂಡಿ ನಕ್ಷೆ", priorityQueue: "ಆದ್ಯತಾ ಪಟ್ಟಿ", repairVerification: "ದುರಸ್ತಿ ಪರಿಶೀಲನೆ",
    noFailed: "ಇನ್ನೂ ವಿಫಲ ದುರಸ್ತಿಗಳಿಲ್ಲ. ದುರಸ್ತಿ ನಂತರ ಮರುಪರಿಶೀಲನೆ ನಡೆಸಿ.", reports: "ನಾಗರಿಕ ವರದಿಗಳು",
    uploadVideo: "ಸಮೀಕ್ಷಾ ವಿಡಿಯೋ ಅಪ್‌ಲೋಡ್", videoFile: "ರಸ್ತೆ ವಿಡಿಯೋ (MP4 / MOV)", gpsFile: "GPS ಟ್ರ್ಯಾಕ್ (.gpx ಅಥವಾ .csv, ಐಚ್ಛಿಕ)",
    gpsOffset: "GPS ಆಫ್‌ಸೆಟ್ (ಸೆ)", upload: "ಅಪ್‌ಲೋಡ್ ಮತ್ತು ವಿಶ್ಲೇಷಿಸಿ", uploading: "ಅಪ್‌ಲೋಡ್ ಆಗುತ್ತಿದೆ…", queued: "ಅಪ್‌ಲೋಡ್ ಆಗಿದೆ. ವಿಶ್ಲೇಷಣೆ ಹಿನ್ನೆಲೆಯಲ್ಲಿ ನಡೆಯುತ್ತದೆ – ಒಂದು ನಿಮಿಷದಲ್ಲಿ ರಿಫ್ರೆಶ್ ಮಾಡಿ.",
    status: "ಸ್ಥಿತಿ", potholes: "ಗುಂಡಿಗಳು", duration: "ಅವಧಿ", uploaded: "ಅಪ್‌ಲೋಡ್", refresh: "ರಿಫ್ರೆಶ್",
    approve: "ಅನುಮೋದಿಸಿ", reject: "ತಿರಸ್ಕರಿಸಿ", pending: "ಬಾಕಿ", approved: "ಅನುಮೋದಿತ", rejected: "ತಿರಸ್ಕೃತ", all: "ಎಲ್ಲಾ",
    confidence: "ವಿಶ್ವಾಸ", frames: "ಫ್ರೇಮ್‌ಗಳು", inPath: "ಮಾರ್ಗದಲ್ಲಿ", authority: "ಪ್ರಾಧಿಕಾರ",
    assign: "ನಿಯೋಜಿಸಿ", contractor: "ಗುತ್ತಿಗೆದಾರ", dueDate: "ಕೊನೆಯ ದಿನಾಂಕ", save: "ಉಳಿಸಿ", notes: "ಟಿಪ್ಪಣಿ",
    reportRepair: "ದುರಸ್ತಿ ಮುಗಿದಿದೆ ಎಂದು ವರದಿ ಮಾಡಿ", afterPhoto: "ದುರಸ್ತಿ ನಂತರದ ಫೋಟೋ", description: "ಏನು ಮಾಡಲಾಗಿದೆ",
    beforeVideo: "ಮೊದಲಿನ ಸಂಚಾರ", afterVideo: "ನಂತರದ ಸಂಚಾರ (ಅದೇ ರಸ್ತೆ, ದುರಸ್ತಿ ನಂತರ)", runCheck: "ಮರುಪರಿಶೀಲನೆ ನಡೆಸಿ",
    Repaired: "ದುರಸ್ತಿಯಾಗಿದೆ", "Not repaired": "ದುರಸ್ತಿಯಾಗಿಲ್ಲ", "Patched badly": "ಕಳಪೆ ದುರಸ್ತಿ", "Not inspected": "ಪರಿಶೀಲಿಸಿಲ್ಲ",
    before: "ಮೊದಲು", after: "ನಂತರ", nothing: "ಇನ್ನೂ ಏನೂ ಇಲ್ಲ.", loading: "ಲೋಡ್ ಆಗುತ್ತಿದೆ…", location: "ಸ್ಥಳ",
    citizenReports: "ನಾಗರಿಕ ವರದಿಗಳು", id: "ಐಡಿ",
    latitude: "ಅಕ್ಷಾಂಶ", longitude: "ರೇಖಾಂಶ", retryGps: "GPS ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ", tapMap: "ಗುಂಡಿ ಇರುವ ಜಾಗವನ್ನು ನಕ್ಷೆಯಲ್ಲಿ ಒತ್ತಿ, ಅಥವಾ ನಿರ್ದೇಶಾಂಕಗಳನ್ನು ಟೈಪ್ ಮಾಡಿ.",
    gpsDenied: "ಈ ಸೈಟ್‌ಗೆ ಸ್ಥಳ ಅನುಮತಿ ನಿರ್ಬಂಧಿಸಲಾಗಿದೆ", gpsHelp: "ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಸ್ಥಳ ಅನುಮತಿ ನೀಡಿ (ವಿಳಾಸದ ಪಕ್ಕದ ಬೀಗದ ಚಿಹ್ನೆ). Mac ನಲ್ಲಿ System Settings > Privacy & Security > Location Services. ಅಥವಾ ಕೆಳಗಿನ ನಕ್ಷೆಯಲ್ಲಿ ಒತ್ತಿ.",
    locSet: "ಸ್ಥಳ ಆಯ್ಕೆಯಾಗಿದೆ", locFromFile: "ಇನ್ನೂ ಸ್ಥಳ ಇಲ್ಲ – ನಿಮ್ಮ ಫೋಟೋ/ವಿಡಿಯೋದಲ್ಲಿ ಉಳಿಸಿದ ಸ್ಥಳವನ್ನು ಬಳಸಲು ಪ್ರಯತ್ನಿಸುತ್ತೇವೆ.",
    staffNote: "ಸಿಬ್ಬಂದಿ ಖಾತೆಗಳನ್ನು ಬಿಬಿಎಂಪಿ ನಿರ್ವಾಹಕರು ರಚಿಸುತ್ತಾರೆ – ಸ್ವಯಂ ನೋಂದಣಿ ಇಲ್ಲ. ನಾಗರಿಕರು: ನಾಗರಿಕ ಟ್ಯಾಬ್ ಬಳಸಿ.",
    showPassword: "ಪಾಸ್‌ವರ್ಡ್ ತೋರಿಸಿ", hidePassword: "ಪಾಸ್‌ವರ್ಡ್ ಮರೆಮಾಡಿ",
    account: "ಖಾತೆ ಮೆನು", myProfile: "ನನ್ನ ಪ್ರೊಫೈಲ್", profile: "ಪ್ರೊಫೈಲ್", personalDetails: "ವೈಯಕ್ತಿಕ ವಿವರಗಳು",
    fullName: "ಪೂರ್ಣ ಹೆಸರು", email: "ಇಮೇಲ್", area: "ಪ್ರದೇಶ / ಬಡಾವಣೆ", optional: "ಐಚ್ಛಿಕ", saveChanges: "ಬದಲಾವಣೆ ಉಳಿಸಿ",
    saved: "ಪ್ರೊಫೈಲ್ ಉಳಿಸಲಾಗಿದೆ.", memberSince: "ಸದಸ್ಯರಾದ ದಿನಾಂಕ", preferences: "ಆದ್ಯತೆಗಳು", language: "ಭಾಷೆ",
    change: "ಬದಲಿಸಿ", newNumber: "ಹೊಸ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ", cancel: "ರದ್ದು", otpSentTo: "OTP ಕಳುಹಿಸಲಾಗಿದೆ:", phoneChanged: "ಮೊಬೈಲ್ ಸಂಖ್ಯೆ ಬದಲಾಗಿದೆ.",
    needFile: "ದಯವಿಟ್ಟು ಗುಂಡಿಯ ಫೋಟೋ ಅಥವಾ ವಿಡಿಯೋ ಸೇರಿಸಿ.", badCoords: "ಅಕ್ಷಾಂಶ -90 ರಿಂದ 90, ರೇಖಾಂಶ -180 ರಿಂದ 180 ಇರಬೇಕು.",
  },
};

const LangCtx = createContext({ lang: "en", setLang: () => {}, t: (k) => k });

function readLang() {
  try { return localStorage.getItem("lang") === "kn" ? "kn" : "en"; } catch { return "en"; }
}

export function LangProvider({ children }) {
  const [lang, setLang] = useState(readLang);
  useEffect(() => {
    document.documentElement.lang = lang;
    try { localStorage.setItem("lang", lang); } catch { /* private mode */ }
  }, [lang]);
  const t = (k) => S[lang][k] ?? S.en[k] ?? k;
  return <LangCtx.Provider value={{ lang, setLang, t }}>{children}</LangCtx.Provider>;
}

export const useLang = () => useContext(LangCtx);
