package nz.studyguider

import java.net.HttpURLConnection
import java.net.URL

private class Answering(path: String, private val code: Int) : HttpURLConnection(URL("http://server$path")) {
    override fun getResponseCode() = code
    override fun connect() {}
    override fun disconnect() {}
    override fun usingProxy() = false
}

fun main() {
    Session.expired.value = false
    check(Answering("/subjects", 200).httpStatus() == 200 && !Session.expired.value)
    check(Answering("/login", 401).httpStatus() == 401 && !Session.expired.value)   // a wrong password, not an ended session
    check(Answering("/subjects", 403).httpStatus() == 403 && !Session.expired.value)
    check(Answering("/subjects", 401).httpStatus() == 401 && Session.expired.value)
    Session.expired.value = false
}
