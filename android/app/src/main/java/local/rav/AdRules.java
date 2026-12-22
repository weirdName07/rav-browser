package local.rav;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.Reader;
import java.util.*;
import java.util.regex.Pattern;

/** Shared across WebViews. Only host and path are examined. */
final class AdRules {
    private final Set<String> domains = new HashSet<>();
    private final Map<String, List<Pattern>> paths = new HashMap<>();

    AdRules(Reader local, Reader bundled, Reader patterns) throws IOException {
        readHosts(local);
        readHosts(bundled);
        try (BufferedReader input = new BufferedReader(patterns)) {
            String line;
            while ((line=input.readLine()) != null) {
                if (line.isEmpty() || line.startsWith("#")) continue;
                String[] rule=line.split(" ", 2);
                paths.computeIfAbsent(rule[0], key -> new ArrayList<>())
                    .add(Pattern.compile(rule[1], Pattern.CASE_INSENSITIVE));
            }
        }
    }

    private void readHosts(Reader source) throws IOException {
        try (BufferedReader input = new BufferedReader(source)) {
            String line;
            while ((line=input.readLine()) != null) {
                if (!line.isEmpty() && !line.startsWith("#")) domains.add(line);
            }
        }
    }

    private boolean matches(String domain, String path) {
        List<Pattern> rules=paths.get(domain);
        if (rules==null || path==null || path.length()>4096) return false;
        for (Pattern rule: rules) if (rule.matcher(path).find()) return true;
        return false;
    }

    boolean blocked(String host, String path) {
        if (host==null || host.isEmpty()) return false;
        host=host.toLowerCase(Locale.ROOT);
        while (host.endsWith(".")) host=host.substring(0,host.length()-1);
        while (!host.isEmpty()) {
            if (domains.contains(host) || matches(host,path)) return true;
            int dot=host.indexOf('.');
            if (dot<0) break;
            host=host.substring(dot+1);
        }
        return matches("*",path);
    }
}
