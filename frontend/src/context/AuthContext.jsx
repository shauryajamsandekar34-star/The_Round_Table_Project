import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { SocialLogin } from "@capgo/capacitor-social-login";
import {
  GoogleAuthProvider,
  createUserWithEmailAndPassword,
  onAuthStateChanged,
  reload,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithCredential,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  updateProfile,
} from "firebase/auth";
import { GOOGLE_WEB_CLIENT_ID } from "../config";
import { auth, isFirebaseConfigured } from "../firebase";
import { apiRequest } from "../lib/api";

const AuthContext = createContext(null);

let nativeGoogleInitialized = false;

export function AuthProvider({ children }) {
  const [firebaseUser, setFirebaseUser] = useState(
    isFirebaseConfigured ? undefined : null
  );
  const [profile, setProfile] = useState(null);
  const [profileLoading, setProfileLoading] = useState(false);

  const refreshProfile = useCallback(async () => {
    if (!auth?.currentUser) {
      setProfile(null);
      return null;
    }
    setProfileLoading(true);
    try {
      const data = await apiRequest("/api/auth/me");
      setProfile(data);
      return data;
    } catch {
      return null;
    } finally {
      setProfileLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isFirebaseConfigured || !auth) return;
    const unsubscribe = onAuthStateChanged(auth, async (user) => {
      setFirebaseUser(user);
      if (user) {
        await refreshProfile();
      } else {
        setProfile(null);
      }
    });
    return unsubscribe;
  }, [refreshProfile]);

  const signInWithGoogle = async () => {
    if (!auth) throw new Error("Firebase is not configured.");

    const isNative = Boolean(window.Capacitor?.isNativePlatform?.());
    if (isNative) {
      if (!GOOGLE_WEB_CLIENT_ID) {
        throw new Error(
          "Native Google Sign-In requires VITE_GOOGLE_WEB_CLIENT_ID in the APK build."
        );
      }
      if (!nativeGoogleInitialized) {
        await SocialLogin.initialize({
          google: {
            webClientId: GOOGLE_WEB_CLIENT_ID,
            mode: "online",
          },
        });
        nativeGoogleInitialized = true;
      }

      const loginResult = await SocialLogin.login({
        provider: "google",
        options: {
          scopes: ["email", "profile"],
          style: "standard",
        },
      });

      const idToken = loginResult?.result?.idToken;
      if (!idToken) {
        throw new Error("Google Sign-In did not return an ID token.");
      }

      const credential = GoogleAuthProvider.credential(idToken);
      return signInWithCredential(auth, credential);
    }

    const provider = new GoogleAuthProvider();
    return signInWithPopup(auth, provider);
  };

  const registerWithEmail = async ({ name, email, password }) => {
    if (!auth) throw new Error("Firebase is not configured.");
    const cred = await createUserWithEmailAndPassword(auth, email, password);
    if (name.trim()) {
      await updateProfile(cred.user, { displayName: name.trim() });
    }
    await sendEmailVerification(cred.user).catch(() => {});
    await refreshProfile();
    return cred.user;
  };

  const loginWithEmail = async ({ email, password }) => {
    if (!auth) throw new Error("Firebase is not configured.");
    return signInWithEmailAndPassword(auth, email, password);
  };

  const resetPassword = async (email) => {
    if (!auth) throw new Error("Firebase is not configured.");
    await sendPasswordResetEmail(auth, email);
  };

  const resendVerification = async () => {
    if (!auth?.currentUser) return;
    await sendEmailVerification(auth.currentUser);
  };

  const reloadUser = async () => {
    if (!auth?.currentUser) return;
    await reload(auth.currentUser);
    setFirebaseUser({ ...auth.currentUser });
    await refreshProfile();
  };

  const logout = async () => {
    if (!auth) return;
    if (window.Capacitor?.isNativePlatform?.() && nativeGoogleInitialized) {
      await SocialLogin.logout({ provider: "google" }).catch(() => {});
    }
    await signOut(auth);
    setProfile(null);
  };

  return (
    <AuthContext.Provider
      value={{
        isFirebaseConfigured,
        user: firebaseUser,
        loading: firebaseUser === undefined,
        profile,
        profileLoading,
        refreshProfile,
        signInWithGoogle,
        registerWithEmail,
        loginWithEmail,
        resetPassword,
        resendVerification,
        reloadUser,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
